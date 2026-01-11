import numpy as np
from pathlib import Path
from typing import List, Optional, Union, Dict, Any, Tuple
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

from ..config import OCRConfig
from ..utils import logger


@dataclass
class TextBlock:
    """Represents a single detected text block."""
    
    text: str
    confidence: float
    bounding_box: List[List[float]]  # [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
    
    @property
    def top_left(self) -> Tuple[float, float]:
        """Get top-left corner coordinates."""
        return (self.bounding_box[0][0], self.bounding_box[0][1])
    
    @property
    def bottom_right(self) -> Tuple[float, float]:
        """Get bottom-right corner coordinates."""
        return (self.bounding_box[2][0], self.bounding_box[2][1])
    
    @property
    def width(self) -> float:
        """Get width of the text block."""
        return self.bounding_box[2][0] - self.bounding_box[0][0]
    
    @property
    def height(self) -> float:
        """Get height of the text block."""
        return self.bounding_box[2][1] - self.bounding_box[0][1]
    
    @property
    def center(self) -> Tuple[float, float]:
        """Get center point of the text block."""
        x = (self.bounding_box[0][0] + self.bounding_box[2][0]) / 2
        y = (self.bounding_box[0][1] + self.bounding_box[2][1]) / 2
        return (x, y)


@dataclass
class OCRResult:
    """Container for OCR extraction results."""
    
    text_blocks: List[TextBlock] = field(default_factory=list)
    raw_text: str = ""
    image_size: Tuple[int, int] = (0, 0)  # (width, height)
    processing_time: float = 0.0
    source_path: Optional[str] = None
    
    @property
    def full_text(self) -> str:
        """Get all text concatenated with layout preservation."""
        if not self.text_blocks:
            return ""
        
        sorted_blocks = sorted(
            self.text_blocks,
            key=lambda b: (b.top_left[1], b.top_left[0])
        )
        
        lines = []
        current_line = []
        last_y = None
        line_threshold = 20  # pixels
        
        for block in sorted_blocks:
            y = block.top_left[1]
            
            if last_y is None or abs(y - last_y) > line_threshold:
                # New line
                if current_line:
                    # Sort current line by x position
                    current_line.sort(key=lambda b: b.top_left[0])
                    lines.append(" ".join(b.text for b in current_line))
                current_line = [block]
            else:
                current_line.append(block)
            
            last_y = y
        
        if current_line:
            current_line.sort(key=lambda b: b.top_left[0])
            lines.append(" ".join(b.text for b in current_line))
        
        return "\n".join(lines)
    
    @property
    def average_confidence(self) -> float:
        """Calculate average confidence across all text blocks."""
        if not self.text_blocks:
            return 0.0
        return sum(b.confidence for b in self.text_blocks) / len(self.text_blocks)
    
    def get_text_in_region(
        self, 
        x1: float, 
        y1: float, 
        x2: float, 
        y2: float
    ) -> List[TextBlock]:
        """Get text blocks within a specified region."""
        result = []
        for block in self.text_blocks:
            bx, by = block.center
            if x1 <= bx <= x2 and y1 <= by <= y2:
                result.append(block)
        return result
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary for serialization."""
        return {
            "text_blocks": [
                {
                    "text": b.text,
                    "confidence": b.confidence,
                    "bounding_box": b.bounding_box
                }
                for b in self.text_blocks
            ],
            "raw_text": self.raw_text,
            "full_text": self.full_text,
            "image_size": self.image_size,
            "average_confidence": self.average_confidence,
            "processing_time": self.processing_time,
            "source_path": self.source_path
        }


class OCREngine:
    """
    OCR Engine wrapper for PaddleOCR.
    
    Provides a high-level interface for extracting text from invoice
    images with configurable settings and batch processing support.
    
    Attributes:
        config: OCR configuration settings
        ocr: PaddleOCR instance (lazy-loaded)
    """
    
    _instance_lock = threading.Lock()
    
    def __init__(self, config: Optional[OCRConfig] = None):
        """
        Initialize the OCR engine with configuration.
        
        Args:
            config: OCR configuration. Uses defaults if not provided.
        """
        self.config = config or OCRConfig()
        self._ocr = None
        self._initialized = False
        logger.info("OCREngine created with config: %s", self.config.model_dump())
    
    def _initialize_ocr(self) -> None:
        """Lazy initialization of PaddleOCR instance."""
        if self._initialized:
            return
        
        with self._instance_lock:
            if self._initialized:
                return
            
            try:
                from paddleocr import PaddleOCR
                
                logger.info("Initializing PaddleOCR engine...")
                
                self._ocr = PaddleOCR(lang=self.config.lang)
                self._initialized = True
                
                logger.info("PaddleOCR initialized (lang=%s)", self.config.lang)
                
            except ImportError as e:
                logger.error("PaddleOCR not installed. Install with: pip install paddleocr paddlepaddle")
                raise ImportError(
                    "PaddleOCR is required but not installed. "
                    "Install with: pip install paddleocr paddlepaddle"
                ) from e
            except Exception as e:
                logger.error("Failed to initialize PaddleOCR: %s", e)
                raise
    
    @property
    def ocr(self):
        """Get the PaddleOCR instance, initializing if necessary."""
        if not self._initialized:
            self._initialize_ocr()
        return self._ocr

    def _parse_ocr_result(self, result: Any, confidence_threshold: float) -> Tuple[List[TextBlock], List[str]]:
        """
        Parse PaddleOCR result into TextBlocks.
        
        Handles multiple output formats from different PaddleOCR versions.
        
        Args:
            result: Raw result from PaddleOCR
            confidence_threshold: Minimum confidence to include
            
        Returns:
            Tuple of (text_blocks, raw_texts)
        """
        text_blocks = []
        raw_texts = []
        
        if result is None:
            return text_blocks, raw_texts
        
        if isinstance(result, list):
            if len(result) == 0:
                return text_blocks, raw_texts
            
            first_item = result[0]
            
            # Check for None (no text detected)
            if first_item is None:
                return text_blocks, raw_texts
            
            if hasattr(first_item, 'get') or hasattr(first_item, '__getitem__'):
                for item in result:
                    try:
                        texts = item.get('rec_texts', []) if hasattr(item, 'get') else item['rec_texts']
                        scores = item.get('rec_scores', []) if hasattr(item, 'get') else item['rec_scores']
                        boxes = None
                        if hasattr(item, 'get'):
                            boxes = item.get('dt_polys') or item.get('rec_polys', [])
                        else:
                            boxes = item.get('dt_polys', None) or item.get('rec_polys', [])
                    except (KeyError, TypeError):
                        texts = getattr(item, 'rec_texts', []) or []
                        scores = getattr(item, 'rec_scores', []) or []
                        boxes = getattr(item, 'dt_polys', None) or getattr(item, 'rec_polys', []) or []
                    
                    if not texts:
                        continue
                    
                    for i, text in enumerate(texts):
                        confidence = float(scores[i]) if scores and i < len(scores) else 1.0
                        
                        if boxes and i < len(boxes):
                            box = boxes[i]
                            if hasattr(box, 'tolist'):
                                box = box.tolist()
                        else:
                            box = [[0, 0], [0, 0], [0, 0], [0, 0]]
                        
                        if confidence >= confidence_threshold:
                            text_blocks.append(TextBlock(
                                text=str(text),
                                confidence=confidence,
                                bounding_box=box  # pyright: ignore[reportArgumentType]
                            ))
                            raw_texts.append(str(text))
                
                return text_blocks, raw_texts
            
            if hasattr(first_item, 'rec_texts'):
                for item in result:
                    texts = getattr(item, 'rec_texts', []) or []
                    scores = getattr(item, 'rec_scores', []) or []
                    boxes = getattr(item, 'dt_polys', None) or getattr(item, 'rec_polys', []) or []
                    
                    for i, text in enumerate(texts):
                        confidence = float(scores[i]) if scores and i < len(scores) else 1.0
                        box = boxes[i].tolist() if boxes and i < len(boxes) and hasattr(boxes[i], 'tolist') else [[0,0],[0,0],[0,0],[0,0]]
                        
                        if confidence >= confidence_threshold:
                            text_blocks.append(TextBlock(
                                text=str(text),
                                confidence=confidence,
                                bounding_box=box  # pyright: ignore[reportArgumentType]
                            ))
                            raw_texts.append(str(text))
                
                return text_blocks, raw_texts
            
            if isinstance(first_item, list):
                detections = []
                
                if len(first_item) > 0:
                    inner = first_item[0]
                    
                    if (isinstance(inner, (list, tuple)) and 
                        len(inner) == 2 and 
                        isinstance(inner[1], tuple)):
                        detections = first_item
                    elif isinstance(inner, list) and len(inner) > 0:
                        if isinstance(first_item[1] if len(first_item) > 1 else None, tuple):
                            detections = result
                        else:
                            detections = first_item
                    else:
                        detections = result
                else:
                    detections = result
                
                for detection in detections:
                    if detection is None:
                        continue
                    
                    if not isinstance(detection, (list, tuple)) or len(detection) < 2:
                        continue
                    
                    box = detection[0]
                    text_info = detection[1]
                    
                    if isinstance(text_info, tuple) and len(text_info) >= 2:
                        text = text_info[0]
                        confidence = float(text_info[1])
                    elif isinstance(text_info, str):
                        text = text_info
                        confidence = 1.0
                    else:
                        continue
                    
                    if hasattr(box, 'tolist'):
                        box = box.tolist()
                    
                    if confidence >= confidence_threshold:
                        text_blocks.append(TextBlock(
                            text=str(text),
                            confidence=confidence,
                            bounding_box=box
                        ))
                        raw_texts.append(str(text))
        
        return text_blocks, raw_texts
    
    def extract_text(
        self, 
        image: Union[str, Path, np.ndarray],
        debug: bool = False,
        save_visualization: Optional[str] = None
    ) -> OCRResult:
        """
        Extract text from a single image.
        
        Args:
            image: Image path or numpy array
            debug: If True, print debug information about OCR result structure
            save_visualization: If provided, save PaddleOCR's annotated image to this path
            
        Returns:
            OCRResult containing extracted text blocks
        """
        import time
        start_time = time.time()
        
        source_path = None
        if isinstance(image, (str, Path)):
            source_path = str(image)
            image_input = source_path
        else:
            image_input = image
        
        if isinstance(image_input, np.ndarray):
            if len(image_input.shape) == 3:
                height, width = image_input.shape[:2]
            else:
                height, width = image_input.shape
        else:
            import cv2
            img = cv2.imread(image_input)
            if img is not None:
                height, width = img.shape[:2]
            else:
                height, width = 0, 0
        
        try:
            result = self.ocr.predict(image_input)  # pyright: ignore[reportOptionalMemberAccess]
            
            if debug:
                print("=" * 60)
                print(f"DEBUG OCR Result for: {source_path}")
                print(f"Result type: {type(result)}")
                print(f"Result is None: {result is None}")
                if result is not None:
                    print(f"Result length: {len(result) if hasattr(result, '__len__') else 'N/A'}")
                    if isinstance(result, list) and len(result) > 0:
                        print(f"First item type: {type(result[0])}")
                        print(f"First item: {result[0]}")
                        if isinstance(result[0], list) and len(result[0]) > 0:
                            print(f"First item[0] type: {type(result[0][0])}")
                            print(f"First item[0]: {result[0][0]}")
                print("=" * 60)
            
            if result is None:
                logger.warning("OCR returned None result for %s", source_path)
                return OCRResult(
                    source_path=source_path,
                    image_size=(width, height),
                    processing_time=time.time() - start_time
                )
            
            if save_visualization and len(result) > 0:
                try:
                    paddle_result = result[0]
                    if hasattr(paddle_result, 'save_to_img'):
                        paddle_result.save_to_img(save_visualization)  # pyright: ignore[reportAttributeAccessIssue]
                        logger.info("Saved annotated image to: %s", save_visualization)
                    elif hasattr(paddle_result, 'img'):
                        import cv2
                        cv2.imwrite(save_visualization, paddle_result.img)  # pyright: ignore[reportAttributeAccessIssue]
                        logger.info("Saved annotated image to: %s", save_visualization)
                except Exception as viz_error:
                    logger.warning("Could not save visualization: %s", viz_error)
            
            text_blocks, raw_texts = self._parse_ocr_result(
                result, 
                self.config.confidence_threshold
            )
            
            processing_time = time.time() - start_time
            
            ocr_result = OCRResult(
                text_blocks=text_blocks,
                raw_text=' '.join(raw_texts),
                image_size=(width, height),
                processing_time=processing_time,
                source_path=source_path
            )
            
            logger.debug(
                "OCR extracted %d text blocks from %s in %.2fs",
                len(text_blocks), source_path or "image", processing_time
            )
            
            return ocr_result
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            logger.error("OCR extraction failed: %s", e)
            return OCRResult(
                source_path=source_path,
                image_size=(width, height),
                processing_time=time.time() - start_time
            )
    
    def extract_text_batch(
        self, 
        images: List[Union[str, Path, np.ndarray]],
        max_workers: Optional[int] = None
    ) -> List[OCRResult]:
        """
        Extract text from multiple images in parallel.
        
        Args:
            images: List of image paths or numpy arrays
            max_workers: Maximum number of parallel workers
            
        Returns:
            List of OCRResult objects in the same order as input
        """
        if max_workers is None:
            max_workers = self.config.max_batch_workers
        
        self._initialize_ocr()
        
        results: List[Optional[OCRResult]] = [None] * len(images)
        
        logger.info("Starting batch OCR for %d images (workers=%d)", 
                   len(images), max_workers)
        
        if max_workers == 1 or len(images) <= 2:
            for i, image in enumerate(images):
                results[i] = self.extract_text(image)
            return results  # type: ignore
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_index = {
                executor.submit(self.extract_text, img): i 
                for i, img in enumerate(images)
            }
            
            for future in as_completed(future_to_index):
                index = future_to_index[future]
                try:
                    results[index] = future.result()
                except Exception as e:
                    logger.error("Batch OCR failed for image %d: %s", index, e)
                    results[index] = OCRResult()
        
        logger.info("Batch OCR complete: %d images processed", len(images))
        return results  # type: ignore
    
    def process_directory(
        self, 
        input_dir: Union[str, Path],
        extensions: Tuple[str, ...] = (".png", ".jpg", ".jpeg", ".tiff", ".bmp"),
        recursive: bool = False
    ) -> Dict[str, OCRResult]:
        """
        Process all images in a directory.
        
        Args:
            input_dir: Directory containing images
            extensions: File extensions to process
            recursive: Whether to search subdirectories
            
        Returns:
            Dictionary mapping file paths to OCRResults
        """
        input_dir = Path(input_dir)
        
        if not input_dir.exists():
            raise FileNotFoundError(f"Directory not found: {input_dir}")
        
        if recursive:
            image_files = [
                f for f in input_dir.rglob("*")
                if f.suffix.lower() in extensions
            ]
        else:
            image_files = [
                f for f in input_dir.iterdir()
                if f.is_file() and f.suffix.lower() in extensions
            ]
        
        if not image_files:
            logger.warning("No images found in %s", input_dir)
            return {}
        
        logger.info("Found %d images in %s", len(image_files), input_dir)
        
        results = self.extract_text_batch([str(f) for f in image_files])
        
        return {str(f): r for f, r in zip(image_files, results)}
    
    def get_layout_analysis(self, ocr_result: OCRResult) -> Dict[str, Any]:
        """
        Analyze the layout of extracted text.
        
        Groups text blocks into logical sections based on position.
        
        Args:
            ocr_result: OCR extraction result
            
        Returns:
            Layout analysis dictionary with sections
        """
        if not ocr_result.text_blocks:
            return {"sections": [], "layout_type": "empty"}
        
        blocks = ocr_result.text_blocks
        width, height = ocr_result.image_size
        
        header_threshold = height * 0.2
        footer_threshold = height * 0.85
        
        header_blocks = []
        body_blocks = []
        footer_blocks = []
        
        for block in blocks:
            y = block.top_left[1]
            if y < header_threshold:
                header_blocks.append(block)
            elif y > footer_threshold:
                footer_blocks.append(block)
            else:
                body_blocks.append(block)
        
        left_column = []
        right_column = []
        center_column = []
        
        for block in body_blocks:
            x = block.center[0]
            if x < width * 0.35:
                left_column.append(block)
            elif x > width * 0.65:
                right_column.append(block)
            else:
                center_column.append(block)
        
        return {
            "sections": {
                "header": [b.text for b in header_blocks],
                "body": {
                    "left": [b.text for b in left_column],
                    "center": [b.text for b in center_column],
                    "right": [b.text for b in right_column]
                },
                "footer": [b.text for b in footer_blocks]
            },
            "layout_type": "multi_column" if (left_column and right_column) else "single_column",
            "total_blocks": len(blocks)
        }