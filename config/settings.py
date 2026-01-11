

from pathlib import Path
from typing import Optional, Tuple
from pydantic import BaseModel, Field


class PreprocessingConfig(BaseModel):
    """Configuration for image preprocessing."""
    
    target_dpi: int = Field(default=300, ge=72, le=600, description="Target DPI for image upscaling")
    min_dimension: int = Field(default=1000, description="Minimum dimension in pixels")
    
    convert_to_grayscale: bool = Field(default=True, description="Convert images to grayscale")
    
    enable_deskewing: bool = Field(default=True, description="Enable automatic deskew correction")
    max_skew_angle: float = Field(default=15.0, description="Maximum skew angle to correct (degrees)")
    
    enable_noise_reduction: bool = Field(default=True, description="Enable noise reduction filter")
    bilateral_d: int = Field(default=9, description="Diameter for bilateral filter")
    bilateral_sigma_color: float = Field(default=75.0, description="Sigma color for bilateral filter")
    bilateral_sigma_space: float = Field(default=75.0, description="Sigma space for bilateral filter")
    
    enable_clahe: bool = Field(default=True, description="Enable CLAHE contrast enhancement")
    clahe_clip_limit: float = Field(default=2.0, description="CLAHE clip limit")
    clahe_tile_size: Tuple[int, int] = Field(default=(8, 8), description="CLAHE tile grid size")
    
    enable_border_removal: bool = Field(default=True, description="Enable automatic border removal")
    border_threshold: int = Field(default=10, description="Threshold for border detection")


class OCRConfig(BaseModel):
    """Configuration for PaddleOCR engine."""
    
    use_angle_cls: bool = Field(default=True, description="Enable text direction classification")
    lang: str = Field(default="en", description="OCR language code")
    
    det_model_dir: Optional[str] = Field(default=None, description="Custom detection model path")
    det_db_thresh: float = Field(default=0.3, description="Detection threshold")
    det_db_box_thresh: float = Field(default=0.6, description="Detection box threshold")
    
    rec_model_dir: Optional[str] = Field(default=None, description="Custom recognition model path")
    
    confidence_threshold: float = Field(default=0.6, ge=0.0, le=1.0, description="Minimum confidence threshold")
    batch_size: int = Field(default=10, ge=1, description="Batch size for processing")
    max_batch_workers: int = Field(default=4, ge=1, description="Max workers for batch processing")
    
    include_bounding_boxes: bool = Field(default=True, description="Include bounding box coordinates")
    preserve_layout: bool = Field(default=True, description="Attempt to preserve text layout")


class PipelineConfig(BaseModel):
    """Main pipeline configuration."""
    
    preprocessing: PreprocessingConfig = Field(default_factory=PreprocessingConfig)
    ocr: OCRConfig = Field(default_factory=OCRConfig)
    
    # Input/Output settings
    input_dir: Path = Field(default=Path("./input"), description="Input directory for invoices")
    output_dir: Path = Field(default=Path("./output"), description="Output directory for results")
    
    # Supported formats
    supported_formats: Tuple[str, ...] = Field(
        default=(".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".pdf"),
        description="Supported input image formats"
    )
    
    # Logging
    log_level: str = Field(default="INFO", description="Logging level")
    log_file: Optional[Path] = Field(default=None, description="Log file path")


# Default configuration instance
default_config = PipelineConfig()
