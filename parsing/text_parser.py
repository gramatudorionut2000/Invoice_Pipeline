import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional, Any, Tuple, Union
from dataclasses import dataclass, field
from dateutil import parser as date_parser

from ..config.patterns import (
    FieldPattern,
    get_all_patterns,
    is_valid_match,
)
from ..utils import logger


@dataclass
class ExtractedField:
    """Container for a single extracted field."""
    
    field_name: str
    value: Any
    raw_match: str
    confidence: float = 1.0
    position: Optional[Tuple[int, int]] = None  # Start, end positions
    pattern_used: Optional[str] = None
    
    def __str__(self):
        return f"{self.field_name}: {self.value}"


@dataclass 
class LineItem:
    """Represents a single invoice line item."""
    
    description: str
    quantity: float = 1.0
    unit_price: Optional[Decimal] = None
    total_price: Optional[Decimal] = None
    raw_text: str = ""
    
    def calculate_total(self) -> Optional[Decimal]:
        """Calculate total from quantity and unit price."""
        if self.unit_price is not None:
            return Decimal(str(self.quantity)) * self.unit_price
        return self.total_price
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "description": self.description,
            "quantity": self.quantity,
            "unit_price": float(self.unit_price) if self.unit_price else None,
            "total_price": float(self.total_price) if self.total_price else None,
            "raw_text": self.raw_text,
        }


@dataclass
class ParsedInvoice:
    """Container for all extracted invoice data."""
    
    invoice_number: Optional[str] = None
    date: Optional[datetime] = None
    due_date: Optional[datetime] = None
    
    total_amount: Optional[Decimal] = None
    subtotal: Optional[Decimal] = None
    tax_amount: Optional[Decimal] = None
    tax_rate: Optional[float] = None
    currency: str = "USD"
    
    vendor_name: Optional[str] = None
    customer_name: Optional[str] = None
    
    po_number: Optional[str] = None
    payment_terms: Optional[str] = None
    
    vendor_address: Optional[str] = None
    vendor_phone: Optional[str] = None
    vendor_email: Optional[str] = None
    
    line_items: List[LineItem] = field(default_factory=list)
    
    raw_text: str = ""
    extracted_fields: List[ExtractedField] = field(default_factory=list)
    parse_warnings: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "invoice_number": self.invoice_number,
            "date": self.date.isoformat() if self.date else None,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "total_amount": float(self.total_amount) if self.total_amount else None,
            "subtotal": float(self.subtotal) if self.subtotal else None,
            "tax_amount": float(self.tax_amount) if self.tax_amount else None,
            "tax_rate": self.tax_rate,
            "currency": self.currency,
            "vendor_name": self.vendor_name,
            "customer_name": self.customer_name,
            "po_number": self.po_number,
            "payment_terms": self.payment_terms,
            "vendor_address": self.vendor_address,
            "vendor_phone": self.vendor_phone,
            "vendor_email": self.vendor_email,
            "line_items": [item.to_dict() for item in self.line_items],
            "parse_warnings": self.parse_warnings,
        }
    
    @property
    def is_valid(self) -> bool:
        """Check if minimum required fields are present."""
        return self.invoice_number is not None or self.total_amount is not None


class TextParser:
    """
    Regex-based text parser for invoice data extraction.
    
    Extracts structured data from OCR text output using configurable
    regex patterns with validation to prevent false positives.
    
    Attributes:
        patterns: Dictionary of field patterns to use
        custom_patterns: Custom patterns
    """
    
    def __init__(
        self,
        patterns: Optional[Dict[str, FieldPattern]] = None,
        custom_patterns: Optional[Dict[str, FieldPattern]] = None,
    ):
        """
        
        Args:
            patterns: Override default patterns
            custom_patterns: Additional custom patterns to be added
        """
        self.patterns = patterns or get_all_patterns()
        
        if custom_patterns:
            self.patterns.update(custom_patterns)
        
        self._compiled_patterns: Dict[str, List[re.Pattern]] = {}
        for name, pattern in self.patterns.items():
            self._compiled_patterns[name] = pattern.compile()
        
        logger.info("TextParser initialized with %d field patterns", len(self.patterns))
    
    
    @staticmethod
    def parse_currency(value: str) -> Optional[Decimal]:
        """
        Parse currency string to Decimal.
        
        Args:
            value: Currency string (e.g., "$1,234.56", "RM 50.00")
            
        Returns:
            Decimal value or None if parsing fails
        """
        if not value:
            return None
        
        try:
            cleaned = re.sub(r'[£$€¥,\s]', '', value)
            cleaned = re.sub(r'^RM|^S\$', '', cleaned, flags=re.IGNORECASE)
            return Decimal(cleaned)
        except (InvalidOperation, ValueError):
            logger.debug("Failed to parse currency: %s", value)
            return None
    
    @staticmethod
    def parse_date(value: str) -> Optional[datetime]:
        """
        Parse date string to datetime.
        
        Args:
            value: Date string in various formats
            
        Returns:
            datetime object or None if parsing fails
        """
        if not value:
            return None
        
        try:
            return date_parser.parse(value, fuzzy=True, dayfirst=True)
        except (ValueError, TypeError):
            logger.debug("Failed to parse date: %s", value)
            return None
    
    @staticmethod
    def parse_percentage(value: str) -> Optional[float]:
        """
        Parse percentage string to float.
        
        Args:
            value: Percentage string (e.g., "8.5")
            
        Returns:
            Float value or None if parsing fails
        """
        if not value:
            return None
        
        try:
            cleaned = re.sub(r'[%\s]', '', value)
            return float(cleaned)
        except ValueError:
            logger.debug("Failed to parse percentage: %s", value)
            return None
    
    @staticmethod
    def clean_text(value: str) -> str:
        """Clean and normalize extracted text."""
        if not value:
            return ""
        
        cleaned = re.sub(r'\s+', ' ', value)
        cleaned = cleaned.strip()
        cleaned = re.sub(r'[|\\]', '', cleaned)
        
        return cleaned
    
    def _post_process(self, field_name: str, value: str) -> Any:
        """Apply post-processing based on field configuration."""
        pattern = self.patterns.get(field_name)
        
        if not pattern or not pattern.post_process:
            return self.clean_text(value)
        
        processor = pattern.post_process
        
        if processor == "parse_currency":
            return self.parse_currency(value)
        elif processor == "parse_date":
            return self.parse_date(value)
        elif processor == "parse_percentage":
            return self.parse_percentage(value)
        else:
            return self.clean_text(value)
    
    def _is_valid_extraction(self, field_name: str, raw_value: str) -> bool:
        """
        Validate an extracted value against field rules.
        
        Checks exclusion lists and minimum requirements.
        
        Args:
            field_name: Name of the field
            raw_value: The raw matched string
            
        Returns:
            True if valid, False if should be rejected
        """
        if not is_valid_match(field_name, raw_value):
            logger.debug(
                "Rejected %s value '%s' - failed validation",
                field_name, raw_value
            )
            return False
        
        if field_name == "invoice_number":
            if len(raw_value.strip()) < 3:
                logger.debug("Rejected invoice_number '%s' - too short", raw_value)
                return False
            
            if len(set(raw_value.replace("-", "").replace("/", ""))) < 2:
                logger.debug("Rejected invoice_number '%s' - all same char", raw_value)
                return False
        
        if field_name == "po_number":
            if not any(c.isdigit() for c in raw_value):
                logger.debug("Rejected po_number '%s' - no digits", raw_value)
                return False
        
        return True
    
    def extract_field(
        self, 
        text: str, 
        field_name: str,
        return_all: bool = False
    ) -> Union[Optional[ExtractedField], List[ExtractedField]]:
        """
        Extract a single field from text with validation.
        
        Args:
            text: Input text to parse
            field_name: Name of the field to extract
            return_all: If True, return all matches instead of first
            
        Returns:
            ExtractedField or list of ExtractedFields, or None
        """
        if field_name not in self._compiled_patterns:
            logger.warning("Unknown field: %s", field_name)
            return [] if return_all else None
        
        patterns = self._compiled_patterns[field_name]
        matches = []
        
        for i, pattern in enumerate(patterns):
            for match in pattern.finditer(text):
                if match.groups():
                    raw_value = match.group(1)
                else:
                    raw_value = match.group(0)
                

                if not self._is_valid_extraction(field_name, raw_value):
                    continue
                
                processed_value = self._post_process(field_name, raw_value)
                
                if processed_value:
                    extracted = ExtractedField(
                        field_name=field_name,
                        value=processed_value,
                        raw_match=raw_value,
                        position=(match.start(), match.end()),
                        pattern_used=f"pattern_{i}"
                    )
                    matches.append(extracted)
                    
                    if not return_all:
                        return extracted
        
        if return_all:
            return matches
        
        return matches[0] if matches else None
    
    def extract_line_items(self, text: str) -> List[LineItem]:
        """
        Extract line items from invoice text.
        
        Args:
            text: Input text containing line items
            
        Returns:
            List of LineItem objects
        """
        items = []
        lines = text.split('\n')
        
        # Patterns for different line item formats
        patterns = [
            # Qty x Description @ Price = Total
            re.compile(
                r'(\d+)\s*[xX×]\s*(.+?)\s*[@]\s*[$£€¥RM]?([\d,]+\.?\d{0,2})\s*[=]?\s*[$£€¥RM]?([\d,]+\.?\d{0,2})',
                re.IGNORECASE
            ),
            # Qty Description UnitPrice Total (tab or multi-space separated)
            re.compile(
                r'^(\d+)\s{2,}([A-Za-z][A-Za-z0-9\s\-.,()]+?)\s{2,}[$£€¥RM]?([\d,]+\.?\d{2})\s{2,}[$£€¥RM]?([\d,]+\.?\d{2})',
                re.MULTILINE
            ),
            # Description Qty UnitPrice Total
            re.compile(
                r'^([A-Za-z][A-Za-z0-9\s\-.,()]{5,40}?)\s{2,}(\d+)\s{2,}[$£€¥RM]?([\d,]+\.?\d{2})\s{2,}[$£€¥RM]?([\d,]+\.?\d{2})',
                re.MULTILINE
            ),
        ]
        
        for line in lines:
            line = line.strip()
            if not line or len(line) < 5:
                continue
            
            # Loop through patterns
            for pattern in patterns:
                match = pattern.search(line)
                if match:
                    groups = match.groups()
                    
                    try:
                        # Determine format based on pattern
                        if len(groups) >= 4:
                            if groups[0].isdigit():
                                qty = float(groups[0])
                                desc = self.clean_text(groups[1])
                                unit_price = self.parse_currency(groups[2])
                                total = self.parse_currency(groups[3])
                            else:
                                desc = self.clean_text(groups[0])
                                qty = float(groups[1])
                                unit_price = self.parse_currency(groups[2])
                                total = self.parse_currency(groups[3])
                            
                            # Validate description isn't a summary line
                            skip_words = ['total', 'subtotal', 'tax', 'grand', 'amount', 'balance']
                            if any(word in desc.lower() for word in skip_words):
                                continue
                            
                            item = LineItem(
                                description=desc,
                                quantity=qty,
                                unit_price=unit_price,
                                total_price=total,
                                raw_text=line
                            )
                            items.append(item)
                            break
                    except (ValueError, IndexError) as e:
                        logger.debug("Failed to parse line item: %s - %s", line, e)
                        continue
        
        # Fallback: simpler patterns for remaining lines
        simple_pattern = re.compile(
            r'^([A-Za-z][A-Za-z0-9\s\-.,()]{5,50}?)\s+[$£€¥RM]?([\d,]+\.?\d{2})$'
        )
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            if any(item.raw_text == line for item in items):
                continue
            
            match = simple_pattern.match(line)
            if match:
                desc = self.clean_text(match.group(1))
                price = self.parse_currency(match.group(2))
                
                # Skip summary lines
                skip_words = ['total', 'subtotal', 'tax', 'shipping', 'discount', 
                             'amount', 'balance', 'due', 'payment', 'change',
                             'cash', 'card', 'tender', 'rounding', 'gst', 'sst']
                if any(word in desc.lower() for word in skip_words):
                    continue
                
                if desc and price:
                    item = LineItem(
                        description=desc,
                        quantity=1.0,
                        total_price=price,
                        raw_text=line
                    )
                    items.append(item)
        
        logger.debug("Extracted %d line items", len(items))
        return items
    
    def parse(self, text: str) -> ParsedInvoice:
        """
        Parse invoice text and extract all fields.
        
        Args:
            text: Raw OCR text from invoice
            
        Returns:
            ParsedInvoice with all extracted data
        """
        result = ParsedInvoice(raw_text=text)
        
        field_mapping = {
            'invoice_number': 'invoice_number',
            'date': 'date',
            'due_date': 'due_date',
            'total_amount': 'total_amount',
            'subtotal': 'subtotal',
            'tax_amount': 'tax_amount',
            'tax_rate': 'tax_rate',
            'vendor_name': 'vendor_name',
            'customer_name': 'customer_name',
            'po_number': 'po_number',
            'payment_terms': 'payment_terms',
            'currency': 'currency',
            'address': 'vendor_address',
            'phone': 'vendor_phone',
            'email': 'vendor_email',
        }
        
        for pattern_name, attr_name in field_mapping.items():
            extracted = self.extract_field(text, pattern_name)
            if extracted:
                setattr(result, attr_name, extracted.value)  # pyright: ignore[reportAttributeAccessIssue]
                result.extracted_fields.append(extracted)  # pyright: ignore[reportArgumentType]
                logger.debug("Extracted %s: %s", pattern_name, extracted.value)  # pyright: ignore[reportAttributeAccessIssue]
        
        result.line_items = self.extract_line_items(text)
        
        if not result.invoice_number:
            result.parse_warnings.append("Invoice number not found")
        if not result.total_amount:
            result.parse_warnings.append("Total amount not found")
        if not result.date:
            result.parse_warnings.append("Invoice date not found")
        
        if result.line_items and result.total_amount:
            items_total = sum(
                item.total_price or Decimal('0') 
                for item in result.line_items
            )
            if items_total > 0:
                expected = items_total + (result.tax_amount or Decimal('0'))
                if abs(expected - result.total_amount) > Decimal('0.02'):
                    result.parse_warnings.append(
                        f"Line items total ({items_total}) + tax doesn't match total ({result.total_amount})"
                    )
        
        logger.info(
            "Parsed invoice: %s fields extracted, %d line items, %d warnings",
            len(result.extracted_fields),
            len(result.line_items),
            len(result.parse_warnings)
        )
        
        return result
    
    def parse_multiple(self, texts: List[str]) -> List[ParsedInvoice]:
        """
        Parse multiple invoice texts.
        
        Args:
            texts: List of OCR text strings
            
        Returns:
            List of ParsedInvoice objects
        """
        return [self.parse(text) for text in texts]
    
    def add_custom_pattern(
        self, 
        field_name: str, 
        patterns: List[str],
        description: str = "",
        post_process: Optional[str] = None,
        exclusions: Optional[set] = None,
        min_digits: int = 0,
    ) -> None:
        """
        Add a custom field pattern.
        
        Args:
            field_name: Name for the new field
            patterns: List of regex pattern strings
            description: Field description
            post_process: Post-processing function name
            exclusions: Set of words to reject
            min_digits: Minimum digits required
        """
        custom_pattern = FieldPattern(
            name=field_name,
            patterns=patterns,
            description=description,
            post_process=post_process,  # pyright: ignore[reportArgumentType]
            exclusions=exclusions or set(),
            min_digits=min_digits,
        )
        
        self.patterns[field_name] = custom_pattern
        self._compiled_patterns[field_name] = custom_pattern.compile()
        
        logger.info("Added custom pattern: %s", field_name)
    
    def get_extraction_summary(self, parsed: ParsedInvoice) -> Dict[str, Any]:
        """
        Get a summary of extraction results.
        
        Args:
            parsed: ParsedInvoice to summarize
            
        Returns:
            Dictionary with extraction statistics
        """
        return {
            "fields_found": len(parsed.extracted_fields),
            "line_items_found": len(parsed.line_items),
            "warnings": len(parsed.parse_warnings),
            "is_valid": parsed.is_valid,
            "fields_extracted": [f.field_name for f in parsed.extracted_fields],
            "missing_required": [
                name for name, pattern in self.patterns.items()
                if pattern.required and not any(
                    f.field_name == name for f in parsed.extracted_fields
                )
            ],
        }