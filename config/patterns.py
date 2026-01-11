import re
from typing import Dict, List, Pattern, Set
from dataclasses import dataclass, field



INVOICE_NUMBER_EXCLUSIONS: Set[str] = {
    # Payment methods
    "cash", "card", "credit", "debit", "visa", "mastercard", "amex", "check",
    "cheque", "wire", "transfer", "paypal", "venmo",
    # Common receipt words
    "receipt", "invoice", "bill", "ticket", "total", "subtotal", "amount",
    "balance", "due", "paid", "change", "tender", "payment",
    # Dates/times
    "date", "time", "today", "monday", "tuesday", "wednesday", "thursday",
    "friday", "saturday", "sunday",
    # Generic words
    "sale", "sales", "order", "customer", "client", "guest", "member",
    "store", "shop", "thank", "thanks", "welcome", "items", "item",
    "quantity", "price", "unit", "each", "copy", "original", "duplicate",
}

PO_NUMBER_EXCLUSIONS: Set[str] = {
    "order", "orders", "ordered", "tickets", "ticket", "items", "item",
    "total", "amount", "quantity", "number", "numbers",
}


@dataclass
class FieldPattern:
    """Configuration for a single field extraction pattern."""
    
    name: str
    patterns: List[str]
    description: str = ""
    flags: int = re.IGNORECASE
    post_process: str = None  # pyright: ignore[reportAssignmentType]
    required: bool = False
    exclusions: Set[str] = field(default_factory=set)  # Words to reject
    min_digits: int = 0  # Minimum digits required in match
    
    def compile(self) -> List[Pattern]:
        """Compile all patterns for this field."""
        return [re.compile(p, self.flags) for p in self.patterns]



INVOICE_NUMBER_PATTERNS = FieldPattern(
    name="invoice_number",
    description="Invoice/Receipt number identifier",
    patterns=[
        # "Invoice #12345" or "Invoice: ABC-12345"
        r'(?:invoice|inv|receipt|rcpt)[\s]*(?:no|number|#|num)?[\s#:.-]*([A-Z]{0,5}[-]?\d{2,}[-A-Z0-9]*)',
        
        # "Invoice #ABC123" - letters then digits
        r'(?:invoice|inv|receipt|rcpt)[\s#:.-]*([A-Z]{1,5}\d{3,}[A-Z0-9]*)',
        
        # Standard formats: INV-001, RCP-12345
        r'\b(INV[-/]?\d{3,12})\b',
        r'\b(RCP[-/]?\d{3,12})\b',
        r'\b(RCPT[-/]?\d{3,12})\b',
        
        # Hash followed by digits: #12345, # 001234
        r'#\s*(\d{4,12})',
        r'#\s*([A-Z]{1,3}[-]?\d{4,12})',
        
        # Common formats with separators: XX-123456, ABC/12345
        r'\b([A-Z]{2,4}[-/]\d{4,12})\b',
        
        # Pure numeric with reasonable length (5-15 digits)
        r'(?:invoice|inv|receipt|rcpt|no|number)[\s#:.-]*(\d{5,15})\b',
        
        # Alphanumeric starting with letter, containing digits: ABC12345
        r'(?:invoice|inv|receipt|rcpt)[\s#:.-]*([A-Z]{1,4}\d{4,}[A-Z0-9]{0,5})\b',
    ],
    required=True,
    exclusions=INVOICE_NUMBER_EXCLUSIONS,
    min_digits=1,
)


DATE_PATTERNS = FieldPattern(
    name="date",
    description="Invoice date in various formats",
    patterns=[
        # Labeled dates (highest priority)
        r'(?:date|dated|invoice date|inv date)[\s:]*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        r'(?:date|dated)[\s:]*([A-Za-z]{3,9}[\s,]+\d{1,2}[\s,]+\d{4})',
        r'(?:date|dated)[\s:]*(\d{4}[-/]\d{1,2}[-/]\d{1,2})',
        
        # Standalone dates (be more careful)
        r'\b(\d{1,2}[/-]\d{1,2}[/-]\d{4})\b',
        r'\b([A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})\b',
        r'\b(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b',
        r'\b(\d{4}[-/]\d{2}[-/]\d{2})\b',  # ISO format
    ],
    post_process="parse_date"
)


DUE_DATE_PATTERNS = FieldPattern(
    name="due_date",
    description="Payment due date",
    patterns=[
        r'(?:due\s*date|payment\s*due|pay\s*by|due\s*by)[\s:]*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
        r'(?:due\s*date|payment\s*due)[\s:]*([A-Za-z]{3,9}[\s,]+\d{1,2}[\s,]+\d{4})',
        r'(?:due|payable)[\s:]*(\d{4}[-/]\d{1,2}[-/]\d{1,2})',
    ],
    post_process="parse_date"
)



TOTAL_AMOUNT_PATTERNS = FieldPattern(
    name="total_amount",
    description="Total invoice amount",
    patterns=[
        r'(?:grand\s*total|total\s*amount|total\s*due|amount\s*due|balance\s*due)[\s:]*[$£€¥RM]?\s*([\d,]+\.\d{2})\b',
        r'(?:grand\s*total|total\s*due)[\s:]*[$£€¥RM]?\s*([\d,]+\.\d{2})\b',
        
        r'\btotal[\s:]*[$£€¥RM]?\s*([\d,]+\.\d{2})\b',
        
        r'(?:total|amount)[\s:]*(?:USD|EUR|GBP|MYR|SGD)?[\s]*[$£€¥RM]?\s*([\d,]+\.\d{2})\b',
    ],
    post_process="parse_currency",
    required=True
)

SUBTOTAL_PATTERNS = FieldPattern(
    name="subtotal",
    description="Subtotal before tax",
    patterns=[
        r'(?:subtotal|sub\s*total|sub-total)[\s:]*[$£€¥RM]?\s*([\d,]+\.\d{2})\b',
        r'(?:net|net\s*amount|before\s*tax)[\s:]*[$£€¥RM]?\s*([\d,]+\.\d{2})\b',
    ],
    post_process="parse_currency"
)


TAX_PATTERNS = FieldPattern(
    name="tax_amount",
    description="Tax/VAT/GST/SST amount",
    patterns=[
        r'(?:tax|vat|gst|sst|hst|sales\s*tax|service\s*tax)[\s:]*[$£€¥RM]?\s*([\d,]+\.\d{2})\b',
        r'(?:tax|vat|gst|sst)[\s]*(?:\d+\.?\d*\s*%)?[\s:]*[$£€¥RM]?\s*([\d,]+\.\d{2})\b',
        
        r'(\d+\.?\d*)\s*%\s*(?:tax|vat|gst|sst)',
    ],
    post_process="parse_currency"
)

TAX_RATE_PATTERNS = FieldPattern(
    name="tax_rate",
    description="Tax/VAT percentage rate",
    patterns=[
        r'(?:tax|vat|gst|sst|hst)[\s]*(?:rate)?[\s:@]*(\d+\.?\d*)\s*%',
        r'(\d+\.?\d*)\s*%\s*(?:tax|vat|gst|sst)',
        r'@\s*(\d+\.?\d*)\s*%',
    ],
    post_process="parse_percentage"
)



VENDOR_PATTERNS = FieldPattern(
    name="vendor_name",
    description="Vendor/Supplier company name",
    patterns=[
        r'(?:from|vendor|supplier|sold\s*by|seller|merchant)[\s:]*([A-Za-z][A-Za-z0-9\s&.,\'-]{2,50})',
        r'(?:bill\s*from|billed\s*by)[\s:]*([A-Za-z][A-Za-z0-9\s&.,\'-]{2,50})',
        
        r'^([A-Z][A-Za-z0-9\s&.,\'-]{2,40}(?:\s+(?:LLC|Inc|Corp|Ltd|Co|Sdn\s*Bhd|Pte|PLC)\.?))\s*$',
    ],
    flags=re.MULTILINE | re.IGNORECASE
)

CUSTOMER_PATTERNS = FieldPattern(
    name="customer_name",
    description="Customer/Bill To name",
    patterns=[
        r'(?:bill\s*to|billed\s*to|customer|client|sold\s*to|ship\s*to)[\s:]*([A-Za-z][A-Za-z0-9\s&.,\'-]{2,50})',
        r'(?:attention|attn)[\s:]*([A-Za-z][A-Za-z0-9\s.,\'-]{2,50})',
    ]
)



PO_NUMBER_PATTERNS = FieldPattern(
    name="po_number",
    description="Purchase Order number",
    patterns=[
        r'(?:p\.?o\.?|purchase\s*order)[\s]*(?:no|number|#)?[\s#:.-]*([A-Z]{0,3}\d{3,15}[A-Z0-9]*)\b',
        r'\bPO[-/]?(\d{4,12})\b',
        
        r'(?:order\s*(?:no|number|#))[\s:.-]*([A-Z]{0,3}\d{4,15})\b',
    ],
    exclusions=PO_NUMBER_EXCLUSIONS,
    min_digits=3, 
)



LINE_ITEM_PATTERNS = FieldPattern(
    name="line_item",
    description="Individual line items with quantity, description, price",
    patterns=[
        # Qty x Description @ Price = Total
        r'(\d+)\s*[xX×]\s*(.+?)\s*[@]\s*[$£€¥RM]?([\d,]+\.?\d{0,2})\s*[=]?\s*[$£€¥RM]?([\d,]+\.?\d{0,2})',
        
        # Qty Description Price Total (tab/multi-space separated)
        r'^(\d+)\s{2,}([A-Za-z][A-Za-z0-9\s\-.,()]+?)\s{2,}[$£€¥RM]?([\d,]+\.\d{2})\s{2,}[$£€¥RM]?([\d,]+\.\d{2})',
        
        # Description Qty UnitPrice Total
        r'^([A-Za-z][A-Za-z0-9\s\-.,()]{5,40}?)\s{2,}(\d+)\s{2,}[$£€¥RM]?([\d,]+\.\d{2})\s{2,}[$£€¥RM]?([\d,]+\.\d{2})',
    ],
    flags=re.MULTILINE
)


PAYMENT_TERMS_PATTERNS = FieldPattern(
    name="payment_terms",
    description="Payment terms (Net 30, etc.)",
    patterns=[
        r'(?:payment\s*)?(?:terms)[\s:]*([A-Za-z0-9\s]{3,30})',
        r'\b(Net\s*\d+)\b',
        r'(Due\s+(?:on|upon)\s+receipt)',
        r'(\d+\s*%\s*\d+\s*Net\s*\d+)',
        r'\b(COD|Cash\s+on\s+Delivery)\b',
    ]
)

CURRENCY_PATTERNS = FieldPattern(
    name="currency",
    description="Currency code or symbol",
    patterns=[
        r'(?:currency)[\s:]*([A-Z]{3})',
        r'\b(USD|EUR|GBP|CAD|AUD|JPY|CNY|MYR|SGD|THB|IDR|PHP)\b',
        r'(RM|S\$)\s*[\d,]+\.\d{2}',
    ]
)

ADDRESS_PATTERNS = FieldPattern(
    name="address",
    description="Street address",
    patterns=[
        r'(\d+\s+[A-Za-z][A-Za-z0-9\s.,#\-]+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Court|Ct|Circle|Cir|Jalan|Jln)[.,]?\s*(?:#?\s*\d+)?)',
        r'(\d+\s+[A-Za-z][A-Za-z0-9\s.,]+,\s*[A-Za-z\s]+,\s*[A-Z]{2}\s*\d{5}(?:-\d{4})?)',
    ]
)

PHONE_PATTERNS = FieldPattern(
    name="phone",
    description="Phone number",
    patterns=[
        r'(?:phone|tel|telephone|ph|fax|hp|mobile)[\s.:]*([+]?[\d\s().-]{10,20})',
        r'([+]?1?[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4})',
        r'([+]?60[-.\s]?\d{1,2}[-.\s]?\d{3,4}[-.\s]?\d{4})',
    ]
)

EMAIL_PATTERNS = FieldPattern(
    name="email",
    description="Email address",
    patterns=[
        r'(?:email|e-mail)[\s.:]*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',
        r'\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})\b',
    ]
)


STANDARD_PATTERNS: Dict[str, FieldPattern] = {
    "invoice_number": INVOICE_NUMBER_PATTERNS,
    "date": DATE_PATTERNS,
    "due_date": DUE_DATE_PATTERNS,
    "total_amount": TOTAL_AMOUNT_PATTERNS,
    "subtotal": SUBTOTAL_PATTERNS,
    "tax_amount": TAX_PATTERNS,
    "tax_rate": TAX_RATE_PATTERNS,
    "vendor_name": VENDOR_PATTERNS,
    "customer_name": CUSTOMER_PATTERNS,
    "po_number": PO_NUMBER_PATTERNS,
    "payment_terms": PAYMENT_TERMS_PATTERNS,
    "currency": CURRENCY_PATTERNS,
    "address": ADDRESS_PATTERNS,
    "phone": PHONE_PATTERNS,
    "email": EMAIL_PATTERNS,
    "line_item": LINE_ITEM_PATTERNS,
}


def get_all_patterns() -> Dict[str, FieldPattern]:
    """Get all standard field patterns."""
    return STANDARD_PATTERNS.copy()


def get_pattern(field_name: str) -> FieldPattern:
    """Get pattern configuration for a specific field."""
    if field_name not in STANDARD_PATTERNS:
        raise KeyError(f"Unknown field pattern: {field_name}")
    return STANDARD_PATTERNS[field_name]


def is_valid_match(field_name: str, matched_value: str) -> bool:
    """
    Check if a matched value is valid (not in exclusion list and meets requirements).
    
    Args:
        field_name: Name of the field
        matched_value: The matched string value
        
    Returns:
        True if valid, False if should be rejected
    """
    pattern = STANDARD_PATTERNS.get(field_name)
    if not pattern:
        return True
    
    if pattern.exclusions:
        if matched_value.lower().strip() in pattern.exclusions:
            return False
    
    if pattern.min_digits > 0:
        digit_count = sum(1 for c in matched_value if c.isdigit())
        if digit_count < pattern.min_digits:
            return False
    
    return True