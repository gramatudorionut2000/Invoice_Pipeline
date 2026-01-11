# Invoice Processing Pipeline

An automated system for extracting and categorizing data from invoice images using PaddleOCR and regular expressions.

## Features

### All Components Implemented ✓

#### 1. Image Preprocessor
Prepares invoice images for optimal OCR performance:
- **Format Conversion**: Supports PNG, JPG, JPEG, TIFF, BMP formats
- **Resolution Adjustment**: Upscales low-resolution images to minimum 300 DPI
- **Deskewing**: Automatic detection and correction of document skew using Hough transform
- **Noise Reduction**: Bilateral filtering to preserve text edges while reducing noise
- **Contrast Enhancement**: CLAHE (Contrast Limited Adaptive Histogram Equalization)
- **Border Removal**: Automatic detection and removal of scanner borders

#### 2. OCR Engine
PaddleOCR-based text extraction:
- **Multi-language Support**: Configurable language (default: English)
- **Confidence Filtering**: Configurable threshold to filter low-confidence results
- **Bounding Box Extraction**: Capture text position for layout-aware parsing
- **Batch Processing**: Parallel processing of multiple invoices
- **Layout Analysis**: Automatic detection of document regions (header, body, footer)
- **GPU Acceleration**: Optional CUDA support for high-volume processing

#### 3. Text Parser
Regex-based structured data extraction:
- **Invoice Number**: Multiple format patterns (INV-XXXX, #XXXX, etc.)
- **Dates**: Invoice date, due date in various formats (MM/DD/YYYY, ISO, natural language)
- **Amounts**: Total, subtotal, tax with currency symbol handling
- **Vendor/Customer**: Company names and contact information
- **Line Items**: Quantity, description, unit price, total extraction
- **Contact Info**: Email, phone, address parsing
- **Custom Patterns**: Add your own regex patterns for specialized fields

#### 4. Product Classifier
Automatic categorization of line items:
- **Keyword Matching**: Exact keyword matching against category dictionaries
- **Fuzzy Matching**: Handles OCR errors using string similarity (fuzzywuzzy)
- **Hierarchical Categories**: Parent/child category relationships
- **15+ Built-in Categories**: Office supplies, electronics, furniture, software, etc.
- **Confidence Scoring**: Classification confidence for each item
- **Review Flagging**: Low-confidence items flagged for manual review

#### 5. Categorization Engine
Flexible rule-based invoice categorization:
- **Configurable Rules**: JSON-based rule definitions
- **Multiple Operators**: equals, contains, greater_than, between, regex_match, etc.
- **Logical Operators**: AND, OR for complex conditions
- **Multiple Actions**: Assign category, add tags, set priority, route to folder
- **Priority Ordering**: Rules evaluated in priority order
- **Stop Processing**: Option to stop after first match
- **Default Rules**: Pre-built rules for common scenarios

#### 6. Output Formatter
Export to multiple formats:
- **JSON**: Structured data with full metadata
- **CSV**: Flat tabular format for spreadsheets
- **Excel**: Multi-sheet workbooks with formatting and summary
- **Summary Reports**: Text-based summary reports
- **Configurable Options**: Customize date formats, delimiters, included fields

## Installation

```bash
# Clone the repository
git clone <repository-url>
cd invoice_pipeline

# Install dependencies
pip install -r requirements.txt

# For GPU support, install paddlepaddle-gpu instead:
# pip install paddlepaddle-gpu

# For Excel export support:
# pip install openpyxl
```

## Quick Start

### Complete Pipeline Example

```python
from invoice_pipeline import (
    ImagePreprocessor,
    OCREngine,
    TextParser,
    ProductClassifier,
    CategorizationEngine,
    OutputFormatter,
)

# 1. Preprocess the image
preprocessor = ImagePreprocessor()
prep_result = preprocessor.process("invoice.png")

# 2. Extract text with OCR
ocr = OCREngine()
ocr_result = ocr.extract_text(prep_result.image)

# 3. Parse structured data
parser = TextParser()
parsed = parser.parse(ocr_result.full_text)

print(f"Invoice #: {parsed.invoice_number}")
print(f"Total: {parsed.total_amount}")

# 4. Classify line items
classifier = ProductClassifier()
classified_items, class_summary = classifier.classify_items(parsed.line_items)

# 5. Apply categorization rules
engine = CategorizationEngine()
categorized = engine.categorize(parsed, classification_summary=class_summary)

print(f"Category: {categorized.category}")
print(f"Priority: {categorized.priority}")
print(f"Tags: {categorized.tags}")

# 6. Export results
formatter = OutputFormatter()
formatter.export_all([categorized], "./output", "invoice_results")
```

### Command Line

```bash
# Process single image
python main.py --input invoice.png --output ./results

# Process directory of invoices
python main.py --input ./invoices/ --output ./results

# With GPU acceleration
python main.py --input invoice.png --gpu

# Save preprocessed images
python main.py --input invoice.png --save-preprocessed

# Text-only output
python main.py --input invoice.png --text-only
```

## Configuration

### Categorization Rules

Rules are defined in JSON format and support complex conditions:

```json
{
  "name": "high_value_invoice",
  "description": "Flag invoices over $10,000",
  "priority": 100,
  "enabled": true,
  "conditions": {
    "conditions": [
      {"field": "total_amount", "operator": "greater_than", "value": 10000}
    ],
    "logical_operator": "and"
  },
  "actions": [
    {"action_type": "set_priority", "value": "high"},
    {"action_type": "add_tag", "value": "high-value"},
    {"action_type": "set_flag", "value": "review_required"}
  ]
}
```

### Creating Custom Rules

```python
from invoice_pipeline import (
    CategorizationEngine,
    Rule,
    ConditionGroup,
    Condition,
    Action,
    Operator,
    ActionType,
)

# Create a custom rule
rule = Rule(
    name="amazon_purchases",
    priority=50,
    conditions=ConditionGroup(
        conditions=[
            Condition(field="vendor_name", operator=Operator.CONTAINS, value="amazon")
        ]
    ),
    actions=[
        Action(ActionType.ASSIGN_CATEGORY, "online_purchases"),
        Action(ActionType.ADD_TAG, "amazon"),
    ]
)

engine = CategorizationEngine()
engine.add_rule(rule)
```

### Export Options

```python
from invoice_pipeline import OutputFormatter, ExportOptions

options = ExportOptions(
    include_raw_text=False,
    json_indent=4,
    csv_delimiter=",",
    excel_include_summary_sheet=True,
    date_format="%Y-%m-%d",
)

formatter = OutputFormatter(options)
formatter.export_all(categorized_invoices, "./output", "results")
```

## Built-in Categories

| Category | Examples |
|----------|----------|
| Office Supplies | Paper, pens, folders, binders |
| Electronics | Computers, monitors, peripherals |
| Furniture | Desks, chairs, cabinets |
| Software | Licenses, subscriptions, SaaS |
| Cleaning | Sanitizer, wipes, cleaning supplies |
| Breakroom | Coffee, cups, kitchen supplies |
| Shipping | Boxes, packing materials, labels |
| Services | Consulting, labor, maintenance |
| Travel | Flights, hotels, mileage |

## Default Categorization Rules

| Rule | Condition | Actions |
|------|-----------|---------|
| High Value | Total > $10,000 | High priority, "high-value" tag |
| Overdue | Past due date | Urgent priority, route to "overdue" |
| Office Supplies | Category match | Route to "office_supplies" folder |
| Technology | Electronics/Software | Route to "technology" folder |
| Small Purchase | Total < $100 | Low priority, "small-purchase" tag |

## Project Structure

```
invoice_pipeline/
├── config/                 # Configuration settings
│   ├── settings.py        # Pydantic config models
│   ├── patterns.py        # Regex pattern library
│   ├── categories.py      # Product category definitions
│   └── rules.py           # Categorization rule definitions
├── preprocessing/          # Image preprocessing
│   └── image_preprocessor.py
├── ocr/                    # OCR engine
│   └── ocr_engine.py
├── parsing/                # Text parsing
│   └── text_parser.py
├── classification/         # Product classification
│   └── product_classifier.py
├── categorization/         # Rule-based categorization
│   └── categorization_engine.py
├── output/                 # Export formatters
│   └── output_formatter.py
├── utils/                  # Shared utilities
│   └── logger.py
├── tests/                  # Unit tests
│   ├── test_preprocessing.py
│   ├── test_ocr.py
│   ├── test_parsing.py
│   ├── test_classification.py
│   ├── test_categorization.py
│   └── test_output.py
├── __init__.py
├── main.py                # Pipeline orchestrator
├── requirements.txt
└── README.md
```

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=. --cov-report=html

# Run specific test file
pytest tests/test_categorization.py -v

# Run specific test
pytest tests/test_output.py::TestJSONExporter -v
```

## API Reference

### ParsedInvoice Fields

| Field | Type | Description |
|-------|------|-------------|
| invoice_number | str | Invoice identifier |
| date | datetime | Invoice date |
| due_date | datetime | Payment due date |
| total_amount | Decimal | Total invoice amount |
| subtotal | Decimal | Pre-tax subtotal |
| tax_amount | Decimal | Tax amount |
| vendor_name | str | Vendor/supplier name |
| customer_name | str | Customer/bill-to name |
| line_items | List[LineItem] | Extracted line items |

### CategorizedInvoice Fields

| Field | Type | Description |
|-------|------|-------------|
| invoice | ParsedInvoice | Original parsed invoice |
| category | str | Assigned category |
| tags | Set[str] | Applied tags |
| priority | str | Priority level |
| flags | Set[str] | Applied flags |
| folder | str | Target folder/route |
| matched_rules | List[str] | Rules that matched |

### Condition Operators

| Operator | Description | Example |
|----------|-------------|---------|
| equals | Exact match | `{"field": "status", "operator": "equals", "value": "paid"}` |
| contains | Substring match | `{"field": "vendor", "operator": "contains", "value": "amazon"}` |
| greater_than | Numeric comparison | `{"field": "total", "operator": "greater_than", "value": 1000}` |
| between | Range check | `{"field": "total", "operator": "between", "value": [100, 500]}` |
| in | List membership | `{"field": "category", "operator": "in", "value": ["a", "b"]}` |
| regex_match | Pattern match | `{"field": "invoice", "operator": "regex_match", "value": "INV-\\d+"}` |

## System Requirements

- Python 3.9 or higher
- 8GB RAM minimum (16GB recommended for batch processing)
- GPU with CUDA support (optional, for high-volume processing)
- SSD recommended for processing large invoice batches

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| paddleocr | >=2.7.0 | OCR engine |
| paddlepaddle | >=2.5.0 | PaddleOCR backend |
| opencv-python | >=4.8.0 | Image preprocessing |
| Pillow | >=10.0.0 | Image handling |
| pydantic | >=2.0.0 | Data validation |
| python-dateutil | >=2.8.0 | Date parsing |
| fuzzywuzzy | >=0.18.0 | Fuzzy matching |
| openpyxl | >=3.1.0 | Excel export (optional) |

## License

MIT License
