import cv2
import numpy as np
from pathlib import Path
from typing import Optional, Tuple, Union
from PIL import Image
from dataclasses import dataclass

from ..config import PreprocessingConfig
from ..utils import logger


@dataclass
class PreprocessingResult:
    """Container for preprocessing results."""
    
    image: np.ndarray
    original_size: Tuple[int, int]
    processed_size: Tuple[int, int]
    skew_angle: Optional[float] = None
    dpi_scaled: bool = False
    operations_applied: list = None  # pyright: ignore[reportAssignmentType]
    
    def __post_init__(self):
        if self.operations_applied is None:
            self.operations_applied = []


class ImagePreprocessor:
    """
    Image preprocessing engine for invoice images.
    
    Prepares invoice images for optimal OCR performance by applying
    various enhancement and normalization techniques.
    
    Attributes:
        config: Preprocessing configuration settings
    """
    
    def __init__(self, config: Optional[PreprocessingConfig] = None):
        """
        Initialize the preprocessor with configuration.
        
        Args:
            config: Preprocessing configuration. Uses defaults if not provided.
        """
        self.config = config or PreprocessingConfig()
        logger.info("ImagePreprocessor initialized with config: %s", self.config.model_dump())
    
    def load_image(self, image_path: Union[str, Path]) -> np.ndarray:
        """
        Load an image from file.
        
        Args:
            image_path: Path to the image file
            
        Returns:
            Image as numpy array (BGR format)
            
        Raises:
            FileNotFoundError: If image file doesn't exist
            ValueError: If image cannot be loaded
        """
        image_path = Path(image_path)
        
        if not image_path.exists():
            raise FileNotFoundError(f"Image not found: {image_path}")
        
        image = cv2.imread(str(image_path))
        
        if image is None:
            try:
                pil_image = Image.open(image_path)
                if pil_image.mode != 'RGB':
                    pil_image = pil_image.convert('RGB')
                image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
            except Exception as e:
                raise ValueError(f"Failed to load image {image_path}: {e}")
        
        logger.debug("Loaded image: %s, shape: %s", image_path, image.shape)
        return image
    
    def convert_to_grayscale(self, image: np.ndarray) -> np.ndarray:
        """
        Convert image to grayscale.
        
        Args:
            image: Input image (BGR or grayscale)
            
        Returns:
            Grayscale image
        """
        if len(image.shape) == 2:
            return image
        
        if len(image.shape) == 3 and image.shape[2] == 3:
            return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        if len(image.shape) == 3 and image.shape[2] == 4:
            return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
        
        raise ValueError(f"Unexpected image shape: {image.shape}")
    
    def adjust_resolution(
        self, 
        image: np.ndarray, 
        current_dpi: Optional[int] = None
    ) -> Tuple[np.ndarray, bool]:
        """
        Adjust image resolution to meet minimum DPI requirements.
        
        Args:
            image: Input image
            current_dpi: Current DPI of the image (estimated if not provided)
            
        Returns:
            Tuple of (adjusted image, whether scaling was applied)
        """
        height, width = image.shape[:2]
        
        if min(height, width) >= self.config.min_dimension:
            return image, False
        
        scale_factor = self.config.min_dimension / min(height, width)
        
        scale_factor = min(scale_factor, 3.0)
        
        new_width = int(width * scale_factor)
        new_height = int(height * scale_factor)
        
        scaled_image = cv2.resize(
            image, 
            (new_width, new_height), 
            interpolation=cv2.INTER_CUBIC
        )
        
        logger.debug(
            "Scaled image from %dx%d to %dx%d (factor: %.2f)",
            width, height, new_width, new_height, scale_factor
        )
        
        return scaled_image, True
    
    def detect_skew_angle(self, image: np.ndarray) -> float:
        """
        Detect the skew angle of the document.
        
        Uses Hough Line Transform to detect dominant line angles.
        
        Args:
            image: Grayscale input image
            
        Returns:
            Detected skew angle in degrees
        """
        if len(image.shape) == 3:
            gray = self.convert_to_grayscale(image)
        else:
            gray = image
        
        edges = cv2.Canny(gray, 50, 150, apertureSize=3)
        
        lines = cv2.HoughLinesP(
            edges,
            rho=1,
            theta=np.pi / 180,
            threshold=100,
            minLineLength=100,
            maxLineGap=10
        )
        
        if lines is None or len(lines) == 0:
            return 0.0
        
        # Calculate angles of detected lines
        angles = []
        for line in lines:
            x1, y1, x2, y2 = line[0]  # pyright: ignore[reportIndexIssue]
            angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            
            # Normalize to range [-45, 45]
            while angle > 45:
                angle -= 90
            while angle < -45:
                angle += 90
            
            angles.append(angle)
        
        if not angles:
            return 0.0
        
        skew_angle = np.median(angles)
        
        logger.debug("Detected skew angle: %.2f degrees", skew_angle)
        return skew_angle  # pyright: ignore[reportReturnType]
    
    def deskew(self, image: np.ndarray, angle: Optional[float] = None) -> Tuple[np.ndarray, float]:
        """
        Correct skew in the document image.
        
        Args:
            image: Input image
            angle: Skew angle to correct. Auto-detected if not provided.
            
        Returns:
            Tuple of (deskewed image, angle corrected)
        """
        if angle is None:
            angle = self.detect_skew_angle(image)
        
        # Skip if angle is negligible or exceeds max threshold
        if abs(angle) < 0.5 or abs(angle) > self.config.max_skew_angle:
            logger.debug("Skipping deskew: angle=%.2f (threshold=%.2f)", 
                        angle, self.config.max_skew_angle)
            return image, 0.0
        
        height, width = image.shape[:2]
        center = (width // 2, height // 2)
        
        # Get rotation matrix
        rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        
        # Calculate new image bounds
        cos_val = abs(rotation_matrix[0, 0])
        sin_val = abs(rotation_matrix[0, 1])
        new_width = int(height * sin_val + width * cos_val)
        new_height = int(height * cos_val + width * sin_val)
        
        # Adjust rotation matrix for new bounds
        rotation_matrix[0, 2] += (new_width - width) / 2
        rotation_matrix[1, 2] += (new_height - height) / 2
        
        # Apply rotation with white background
        if len(image.shape) == 3:
            border_value = (255, 255, 255)
        else:
            border_value = 255
        
        deskewed = cv2.warpAffine(  # pyright: ignore[reportCallIssue]
            image,
            rotation_matrix,
            (new_width, new_height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=border_value  # pyright: ignore[reportArgumentType]
        )
        
        logger.debug("Deskewed image by %.2f degrees", angle)
        return deskewed, angle
    
    def reduce_noise(self, image: np.ndarray) -> np.ndarray:
        """
        Apply noise reduction using bilateral filtering.
        
        Bilateral filtering preserves edges while reducing noise,
        making it ideal for document processing.
        
        Args:
            image: Input image
            
        Returns:
            Noise-reduced image
        """
        denoised = cv2.bilateralFilter(
            image,
            d=self.config.bilateral_d,
            sigmaColor=self.config.bilateral_sigma_color,
            sigmaSpace=self.config.bilateral_sigma_space
        )
        
        logger.debug("Applied bilateral noise reduction")
        return denoised
    
    def enhance_contrast(self, image: np.ndarray) -> np.ndarray:
        """
        Enhance contrast using CLAHE (Contrast Limited Adaptive Histogram Equalization).
        
        CLAHE applies histogram equalization to small tiles of the image,
        providing better local contrast enhancement.
        
        Args:
            image: Input grayscale image
            
        Returns:
            Contrast-enhanced image
        """
        # Ensure grayscale for CLAHE
        if len(image.shape) == 3:
            lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
            l_channel, a_channel, b_channel = cv2.split(lab)
            
            clahe = cv2.createCLAHE(
                clipLimit=self.config.clahe_clip_limit,
                tileGridSize=self.config.clahe_tile_size
            )
            
            l_channel = clahe.apply(l_channel)
            enhanced_lab = cv2.merge([l_channel, a_channel, b_channel])
            enhanced = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)
        else:
            clahe = cv2.createCLAHE(
                clipLimit=self.config.clahe_clip_limit,
                tileGridSize=self.config.clahe_tile_size
            )
            enhanced = clahe.apply(image)
        
        logger.debug("Applied CLAHE contrast enhancement")
        return enhanced
    
    def remove_borders(self, image: np.ndarray) -> np.ndarray:
        """
        Remove dark borders from scanned documents.
        
        Detects and crops out scanner borders or margins that may
        interfere with OCR accuracy.
        
        Args:
            image: Input image
            
        Returns:
            Image with borders removed
        """
        if len(image.shape) == 3:
            gray = self.convert_to_grayscale(image)
        else:
            gray = image
        
        _, binary = cv2.threshold(
            gray, 
            self.config.border_threshold, 
            255, 
            cv2.THRESH_BINARY
        )
        
        # Find contours
        contours, _ = cv2.findContours(
            binary, 
            cv2.RETR_EXTERNAL, 
            cv2.CHAIN_APPROX_SIMPLE
        )
        
        if not contours:
            return image
        
        # Find the largest contour (assumed to be the document)
        largest_contour = max(contours, key=cv2.contourArea)
        x, y, w, h = cv2.boundingRect(largest_contour)
        
        # Add small margin to avoid cutting content
        margin = 5
        x = max(0, x - margin)
        y = max(0, y - margin)
        w = min(image.shape[1] - x, w + 2 * margin)
        h = min(image.shape[0] - y, h + 2 * margin)
        
        # Only crop if the detected region is significantly smaller
        height, width = image.shape[:2]
        if w < width * 0.9 or h < height * 0.9:
            cropped = image[y:y+h, x:x+w]
            logger.debug("Removed borders: cropped from %dx%d to %dx%d", 
                        width, height, w, h)
            return cropped
        
        return image
    
    def binarize(self, image: np.ndarray, adaptive: bool = True) -> np.ndarray:
        """
        Convert image to binary (black and white).
        
        Args:
            image: Input grayscale image
            adaptive: Use adaptive thresholding for better results
            
        Returns:
            Binary image
        """
        # Ensure grayscale
        if len(image.shape) == 3:
            gray = self.convert_to_grayscale(image)
        else:
            gray = image
        
        if adaptive:
            binary = cv2.adaptiveThreshold(
                gray,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                blockSize=11,
                C=2
            )
        else:
            _, binary = cv2.threshold(
                gray, 
                0, 
                255, 
                cv2.THRESH_BINARY + cv2.THRESH_OTSU
            )
        
        logger.debug("Applied binarization (adaptive=%s)", adaptive)
        return binary
    
    def process(
        self, 
        image_input: Union[str, Path, np.ndarray],
        return_color: bool = False
    ) -> PreprocessingResult:
        """
        Apply full preprocessing pipeline to an image.
        
        Args:
            image_input: Image path or numpy array
            return_color: If True, return color image (only grayscale conversion skipped)
            
        Returns:
            PreprocessingResult containing processed image and metadata
        """
        operations = []
        
        # Load image if path provided
        if isinstance(image_input, (str, Path)):
            image = self.load_image(image_input)
            operations.append("load")
        else:
            image = image_input.copy()
        
        original_size = (image.shape[1], image.shape[0])
        skew_angle = None
        dpi_scaled = False
        
        image, dpi_scaled = self.adjust_resolution(image)
        if dpi_scaled:
            operations.append("resolution_adjust")
        
        if self.config.enable_border_removal:
            image = self.remove_borders(image)
            operations.append("border_removal")
        
        if self.config.convert_to_grayscale and not return_color:
            image = self.convert_to_grayscale(image)
            operations.append("grayscale")
        
        if self.config.enable_noise_reduction:
            image = self.reduce_noise(image)
            operations.append("noise_reduction")
        
        if self.config.enable_clahe:
            image = self.enhance_contrast(image)
            operations.append("clahe")
        
        if self.config.enable_deskewing:
            image, skew_angle = self.deskew(image)
            if abs(skew_angle) > 0.1:
                operations.append("deskew")
        
        processed_size = (image.shape[1], image.shape[0])
        
        result = PreprocessingResult(
            image=image,
            original_size=original_size,
            processed_size=processed_size,
            skew_angle=skew_angle,
            dpi_scaled=dpi_scaled,
            operations_applied=operations
        )
        
        logger.info(
            "Preprocessing complete: %s -> %s, operations: %s",
            original_size, processed_size, operations
        )
        
        return result
    
    def save_image(
        self, 
        image: np.ndarray, 
        output_path: Union[str, Path],
        quality: int = 95
    ) -> Path:
        """
        Save processed image to file.
        
        Args:
            image: Image to save
            output_path: Destination path
            quality: JPEG quality (1-100)
            
        Returns:
            Path to saved image
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        ext = output_path.suffix.lower()
        
        if ext in ['.jpg', '.jpeg']:
            cv2.imwrite(
                str(output_path), 
                image, 
                [cv2.IMWRITE_JPEG_QUALITY, quality]
            )
        elif ext == '.png':
            cv2.imwrite(
                str(output_path), 
                image, 
                [cv2.IMWRITE_PNG_COMPRESSION, 3]
            )
        else:
            cv2.imwrite(str(output_path), image)
        
        logger.info("Saved preprocessed image to: %s", output_path)
        return output_path
