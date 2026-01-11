import json
import csv
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Any, Optional, Union
from dataclasses import dataclass
from abc import ABC, abstractmethod

from ..categorization.categorization_engine import CategorizedInvoice, CategorizationResult
from ..utils import logger


class DecimalEncoder(json.JSONEncoder):
    """Custom JSON encoder that handles Decimal and datetime objects."""
    
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, set):
            return list(obj)
        return super().default(obj)


@dataclass
class ExportOptions:
    """Options for controlling export behavior."""
    
    include_raw_text: bool = False
    include_metadata: bool = True
    timestamp_format: str = "%Y-%m-%d %H:%M:%S"
    date_format: str = "%Y-%m-%d"
    
    json_indent: int = 2
    json_sort_keys: bool = False
    
    csv_delimiter: str = ","
    csv_quoting: int = csv.QUOTE_MINIMAL
    csv_include_header: bool = True
    
    excel_sheet_per_category: bool = True
    excel_auto_column_width: bool = True
    excel_include_summary_sheet: bool = True
    excel_date_format: str = "YYYY-MM-DD"
    excel_currency_format: str = '"$"#,##0.00'


class BaseExporter(ABC):
    """Base class for all exporters."""
    
    def __init__(self, options: Optional[ExportOptions] = None):
        """Initialize with export options."""
        self.options = options or ExportOptions()
    
    @abstractmethod
    def export(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """Export data to the specified path."""
        pass
    
    def _format_datetime(self, dt: Optional[datetime]) -> Optional[str]:
        """Format a datetime object."""
        if dt is None:
            return None
        return dt.strftime(self.options.timestamp_format)
    
    def _format_date(self, dt: Optional[datetime]) -> Optional[str]:
        """Format a date only."""
        if dt is None:
            return None
        return dt.strftime(self.options.date_format)
    
    def _format_currency(self, amount: Optional[Decimal]) -> Optional[str]:
        """Format a currency amount."""
        if amount is None:
            return None
        return f"${float(amount):,.2f}"


class JSONExporter(BaseExporter):
    """Export invoice data to JSON format."""
    
    def export(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """
        Export categorized invoices to JSON.
        
        Args:
            data: Single invoice or list of invoices
            output_path: Output file path
            
        Returns:
            Path to exported file
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        if isinstance(data, CategorizedInvoice):
            data = [data]
        
        export_data = {
            "export_timestamp": datetime.now().isoformat(),
            "invoice_count": len(data),
            "invoices": [self._serialize_invoice(inv) for inv in data],
        }
        
        if self.options.include_metadata:
            export_data["metadata"] = {
                "format": "json",
                "version": "1.0",
                "options": {
                    "include_raw_text": self.options.include_raw_text,
                }
            }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(
                export_data,
                f,
                cls=DecimalEncoder,
                indent=self.options.json_indent,
                sort_keys=self.options.json_sort_keys,
                ensure_ascii=False,
            )
        
        logger.info("Exported %d invoices to JSON: %s", len(data), output_path)
        return output_path
    
    def _serialize_invoice(self, categorized: CategorizedInvoice) -> Dict[str, Any]:
        """Serialize a categorized invoice."""
        invoice = categorized.invoice
        
        result = {
            "invoice_number": invoice.invoice_number,
            "date": self._format_date(invoice.date),
            "due_date": self._format_date(invoice.due_date),
            "vendor_name": invoice.vendor_name,
            "customer_name": invoice.customer_name,
            "total_amount": float(invoice.total_amount) if invoice.total_amount else None,
            "subtotal": float(invoice.subtotal) if invoice.subtotal else None,
            "tax_amount": float(invoice.tax_amount) if invoice.tax_amount else None,
            "tax_rate": invoice.tax_rate,
            "currency": invoice.currency,
            "po_number": invoice.po_number,
            "payment_terms": invoice.payment_terms,
            "line_items": [
                {
                    "description": item.description,
                    "quantity": item.quantity,
                    "unit_price": float(item.unit_price) if item.unit_price else None,
                    "total_price": float(item.total_price) if item.total_price else None,
                }
                for item in invoice.line_items
            ],
            "categorization": {
                "category": categorized.category,
                "tags": list(categorized.tags),
                "priority": categorized.priority,
                "flags": list(categorized.flags),
                "folder": categorized.folder,
                "notes": categorized.notes,
                "matched_rules": categorized.matched_rules,
            },
        }
        
        if self.options.include_raw_text:
            result["raw_text"] = invoice.raw_text
        
        if categorized.classification_summary:
            result["classification_summary"] = categorized.classification_summary.to_dict()
        
        return result


class CSVExporter(BaseExporter):
    """Export invoice data to CSV format."""
    
    # Column definitions for main invoice export
    INVOICE_COLUMNS = [
        ("invoice_number", "Invoice Number"),
        ("date", "Date"),
        ("due_date", "Due Date"),
        ("vendor_name", "Vendor"),
        ("customer_name", "Customer"),
        ("subtotal", "Subtotal"),
        ("tax_amount", "Tax"),
        ("total_amount", "Total"),
        ("currency", "Currency"),
        ("po_number", "PO Number"),
        ("payment_terms", "Payment Terms"),
        ("category", "Category"),
        ("priority", "Priority"),
        ("tags", "Tags"),
        ("line_item_count", "Line Items"),
    ]
    
    # Column definitions for line items export
    LINE_ITEM_COLUMNS = [
        ("invoice_number", "Invoice Number"),
        ("line_number", "Line #"),
        ("description", "Description"),
        ("quantity", "Quantity"),
        ("unit_price", "Unit Price"),
        ("total_price", "Total"),
        ("category", "Product Category"),
    ]
    
    def export(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """
        Export categorized invoices to CSV.
        
        Args:
            data: Single invoice or list of invoices
            output_path: Output file path
            
        Returns:
            Path to exported file
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        if isinstance(data, CategorizedInvoice):
            data = [data]
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(
                f,
                delimiter=self.options.csv_delimiter,
                quoting=self.options.csv_quoting,  # pyright: ignore[reportArgumentType]
            )
            
            # Write header
            if self.options.csv_include_header:
                writer.writerow([col[1] for col in self.INVOICE_COLUMNS])
            
            # Write data rows
            for categorized in data:
                row = self._invoice_to_row(categorized)
                writer.writerow(row)
        
        logger.info("Exported %d invoices to CSV: %s", len(data), output_path)
        return output_path
    
    def export_line_items(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """
        Export line items to a separate CSV.
        
        Args:
            data: Single invoice or list of invoices
            output_path: Output file path
            
        Returns:
            Path to exported file
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        if isinstance(data, CategorizedInvoice):
            data = [data]
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(
                f,
                delimiter=self.options.csv_delimiter,
                quoting=self.options.csv_quoting,  # pyright: ignore[reportArgumentType]
            )
            
            # Write header
            if self.options.csv_include_header:
                writer.writerow([col[1] for col in self.LINE_ITEM_COLUMNS])
            
            # Write line items
            for categorized in data:
                invoice = categorized.invoice
                classified_items = categorized.classified_items or []
                
                for i, item in enumerate(invoice.line_items, 1):
                    # Get classification if available
                    item_category = "unknown"
                    if i <= len(classified_items):
                        item_category = classified_items[i-1].classification.category
                    
                    row = [
                        invoice.invoice_number or "",
                        i,
                        item.description,
                        item.quantity,
                        float(item.unit_price) if item.unit_price else "",
                        float(item.total_price) if item.total_price else "",
                        item_category,
                    ]
                    writer.writerow(row)
        
        logger.info("Exported line items to CSV: %s", output_path)
        return output_path
    
    def _invoice_to_row(self, categorized: CategorizedInvoice) -> List[Any]:
        """Convert a categorized invoice to a CSV row."""
        invoice = categorized.invoice
        
        return [
            invoice.invoice_number or "",
            self._format_date(invoice.date) or "",
            self._format_date(invoice.due_date) or "",
            invoice.vendor_name or "",
            invoice.customer_name or "",
            float(invoice.subtotal) if invoice.subtotal else "",
            float(invoice.tax_amount) if invoice.tax_amount else "",
            float(invoice.total_amount) if invoice.total_amount else "",
            invoice.currency,
            invoice.po_number or "",
            invoice.payment_terms or "",
            categorized.category,
            categorized.priority,
            "; ".join(categorized.tags),
            len(invoice.line_items),
        ]


class ExcelExporter(BaseExporter):
    """Export invoice data to Excel format."""
    
    def __init__(self, options: Optional[ExportOptions] = None):
        """Initialize the Excel exporter."""
        super().__init__(options)
        self._openpyxl_available = self._check_openpyxl()
    
    def _check_openpyxl(self) -> bool:
        """Check if openpyxl is available."""
        try:
            import openpyxl
            return True
        except ImportError:
            return False
    
    def export(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """
        Export categorized invoices to Excel.
        
        Args:
            data: Single invoice or list of invoices
            output_path: Output file path
            
        Returns:
            Path to exported file
        """
        if not self._openpyxl_available:
            raise ImportError(
                "openpyxl is required for Excel export. "
                "Install with: pip install openpyxl"
            )
        
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        if isinstance(data, CategorizedInvoice):
            data = [data]
        
        wb = Workbook()
        
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        if self.options.excel_include_summary_sheet:
            ws_summary = wb.active
            ws_summary.title = "Summary"  # pyright: ignore[reportOptionalMemberAccess]
            self._create_summary_sheet(ws_summary, data, header_font, header_fill, header_alignment)
        else:
            wb.remove(wb.active)  # pyright: ignore[reportArgumentType]
        
        ws_invoices = wb.create_sheet("Invoices")
        self._create_invoices_sheet(ws_invoices, data, header_font, header_fill, header_alignment, thin_border)
        
        ws_items = wb.create_sheet("Line Items")
        self._create_line_items_sheet(ws_items, data, header_font, header_fill, header_alignment, thin_border)
        
        if self.options.excel_sheet_per_category:
            categories = set(inv.category for inv in data)
            for category in sorted(categories):
                if category and category != "uncategorized":
                    category_data = [inv for inv in data if inv.category == category]
                    ws_cat = wb.create_sheet(f"Cat_{category[:20]}")
                    self._create_invoices_sheet(ws_cat, category_data, header_font, header_fill, header_alignment, thin_border)
        
        wb.save(output_path)
        
        logger.info("Exported %d invoices to Excel: %s", len(data), output_path)
        return output_path
    
    def _create_summary_sheet(self, ws, data: List[CategorizedInvoice], header_font, header_fill, header_alignment):
        """Create the summary sheet."""
        from openpyxl.styles import Font
        
        ws['A1'] = "Invoice Processing Summary"
        ws['A1'].font = Font(bold=True, size=16)
        ws.merge_cells('A1:D1')
        
        ws['A3'] = "Generated:"
        ws['B3'] = datetime.now().strftime(self.options.timestamp_format)
        
        ws['A4'] = "Total Invoices:"
        ws['B4'] = len(data)
        
        total_amount = sum(
            float(inv.invoice.total_amount or 0) 
            for inv in data
        )
        ws['A5'] = "Total Amount:"
        ws['B5'] = f"${total_amount:,.2f}"
        
        ws['A7'] = "Category Breakdown"
        ws['A7'].font = Font(bold=True, size=12)
        
        categories = {}
        for inv in data:
            cat = inv.category
            if cat not in categories:
                categories[cat] = {"count": 0, "amount": 0}
            categories[cat]["count"] += 1
            categories[cat]["amount"] += float(inv.invoice.total_amount or 0)
        
        row = 8
        ws[f'A{row}'] = "Category"
        ws[f'B{row}'] = "Count"
        ws[f'C{row}'] = "Total Amount"
        for cell in [ws[f'A{row}'], ws[f'B{row}'], ws[f'C{row}']]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
        
        row += 1
        for cat, stats in sorted(categories.items()):
            ws[f'A{row}'] = cat
            ws[f'B{row}'] = stats["count"]
            ws[f'C{row}'] = f"${stats['amount']:,.2f}"
            row += 1
        
        row += 2
        ws[f'A{row}'] = "Priority Breakdown"
        ws[f'A{row}'].font = Font(bold=True, size=12)
        
        priorities = {}
        for inv in data:
            p = inv.priority
            priorities[p] = priorities.get(p, 0) + 1
        
        row += 1
        ws[f'A{row}'] = "Priority"
        ws[f'B{row}'] = "Count"
        for cell in [ws[f'A{row}'], ws[f'B{row}']]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
        
        row += 1
        for priority, count in sorted(priorities.items()):
            ws[f'A{row}'] = priority
            ws[f'B{row}'] = count
            row += 1
        
        ws.column_dimensions['A'].width = 20
        ws.column_dimensions['B'].width = 15
        ws.column_dimensions['C'].width = 15
    
    def _create_invoices_sheet(self, ws, data: List[CategorizedInvoice], header_font, header_fill, header_alignment, border):
        """Create the invoices sheet."""
        from openpyxl.utils import get_column_letter
        
        headers = [
            "Invoice #", "Date", "Due Date", "Vendor", "Customer",
            "Subtotal", "Tax", "Total", "Currency", "PO #",
            "Category", "Priority", "Tags", "Items"
        ]
        
        # Write headers
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
        
        # Write data
        for row_num, categorized in enumerate(data, 2):
            invoice = categorized.invoice
            row_data = [
                invoice.invoice_number or "",
                self._format_date(invoice.date) or "",
                self._format_date(invoice.due_date) or "",
                invoice.vendor_name or "",
                invoice.customer_name or "",
                float(invoice.subtotal) if invoice.subtotal else None,
                float(invoice.tax_amount) if invoice.tax_amount else None,
                float(invoice.total_amount) if invoice.total_amount else None,
                invoice.currency,
                invoice.po_number or "",
                categorized.category,
                categorized.priority,
                "; ".join(categorized.tags),
                len(invoice.line_items),
            ]
            
            for col, value in enumerate(row_data, 1):
                cell = ws.cell(row=row_num, column=col, value=value)
                cell.border = border
        
        if self.options.excel_auto_column_width:
            for col in range(1, len(headers) + 1):
                max_length = len(str(headers[col-1]))
                for row in range(2, len(data) + 2):
                    cell_value = ws.cell(row=row, column=col).value
                    if cell_value:
                        max_length = max(max_length, len(str(cell_value)))
                ws.column_dimensions[get_column_letter(col)].width = min(max_length + 2, 50)
    
    def _create_line_items_sheet(self, ws, data: List[CategorizedInvoice], header_font, header_fill, header_alignment, border):
        """Create the line items sheet."""
        from openpyxl.utils import get_column_letter
        
        headers = ["Invoice #", "Line #", "Description", "Quantity", "Unit Price", "Total", "Category"]
        
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
        
        row_num = 2
        for categorized in data:
            invoice = categorized.invoice
            classified_items = categorized.classified_items or []
            
            for i, item in enumerate(invoice.line_items, 1):
                item_category = "unknown"
                if i <= len(classified_items):
                    item_category = classified_items[i-1].classification.category
                
                row_data = [
                    invoice.invoice_number or "",
                    i,
                    item.description,
                    item.quantity,
                    float(item.unit_price) if item.unit_price else None,
                    float(item.total_price) if item.total_price else None,
                    item_category,
                ]
                
                for col, value in enumerate(row_data, 1):
                    cell = ws.cell(row=row_num, column=col, value=value)
                    cell.border = border
                
                row_num += 1
        
        if self.options.excel_auto_column_width:
            for col in range(1, len(headers) + 1):
                ws.column_dimensions[get_column_letter(col)].width = 15
            ws.column_dimensions['C'].width = 40  # Description column wider


class OutputFormatter:
    """
    Main output formatter class that provides a unified interface
    for exporting invoice data to various formats.
    """
    
    def __init__(self, options: Optional[ExportOptions] = None):
        """
        Initialize the output formatter.
        
        Args:
            options: Export options for all formats
        """
        self.options = options or ExportOptions()
        self._json_exporter = JSONExporter(self.options)
        self._csv_exporter = CSVExporter(self.options)
        self._excel_exporter = ExcelExporter(self.options)
    
    def to_json(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """Export to JSON format."""
        return self._json_exporter.export(data, output_path)
    
    def to_csv(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """Export to CSV format."""
        return self._csv_exporter.export(data, output_path)
    
    def to_csv_line_items(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """Export line items to CSV format."""
        return self._csv_exporter.export_line_items(data, output_path)
    
    def to_excel(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_path: Union[str, Path],
    ) -> Path:
        """Export to Excel format."""
        return self._excel_exporter.export(data, output_path)
    
    def export_all(
        self,
        data: Union[CategorizedInvoice, List[CategorizedInvoice]],
        output_dir: Union[str, Path],
        base_name: str = "invoices",
    ) -> Dict[str, Path]:
        """
        Export to all supported formats.
        
        Args:
            data: Invoice data to export
            output_dir: Output directory
            base_name: Base filename (without extension)
            
        Returns:
            Dictionary mapping format names to output paths
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        results = {}
        
        results["json"] = self.to_json(data, output_dir / f"{base_name}.json")
        
        results["csv"] = self.to_csv(data, output_dir / f"{base_name}.csv")
        results["csv_line_items"] = self.to_csv_line_items(data, output_dir / f"{base_name}_line_items.csv")
        
        try:
            results["excel"] = self.to_excel(data, output_dir / f"{base_name}.xlsx")
        except ImportError:
            logger.warning("Excel export skipped - openpyxl not installed")
        
        logger.info("Exported to all formats in: %s", output_dir)
        return results
    
    def generate_summary_report(
        self,
        data: List[CategorizedInvoice],
        result: Optional[CategorizationResult] = None,
    ) -> str:
        """
        Generate a text summary report.
        
        Args:
            data: List of categorized invoices
            result: Optional categorization result for statistics
            
        Returns:
            Formatted summary report as string
        """
        lines = [
            "=" * 60,
            "INVOICE PROCESSING SUMMARY REPORT",
            "=" * 60,
            f"Generated: {datetime.now().strftime(self.options.timestamp_format)}",
            "",
            "OVERVIEW",
            "-" * 40,
            f"Total Invoices Processed: {len(data)}",
        ]
        
        total_amount = sum(float(inv.invoice.total_amount or 0) for inv in data)
        lines.append(f"Total Amount: ${total_amount:,.2f}")
        
        lines.extend([
            "",
            "CATEGORY BREAKDOWN",
            "-" * 40,
        ])
        
        categories = {}
        for inv in data:
            cat = inv.category
            if cat not in categories:
                categories[cat] = {"count": 0, "amount": 0}
            categories[cat]["count"] += 1
            categories[cat]["amount"] += float(inv.invoice.total_amount or 0)
        
        for cat, stats in sorted(categories.items(), key=lambda x: -x[1]["amount"]):
            lines.append(f"  {cat}: {stats['count']} invoices, ${stats['amount']:,.2f}")
        
        lines.extend([
            "",
            "PRIORITY BREAKDOWN",
            "-" * 40,
        ])
        
        priorities = {}
        for inv in data:
            p = inv.priority
            priorities[p] = priorities.get(p, 0) + 1
        
        for priority, count in sorted(priorities.items()):
            lines.append(f"  {priority}: {count} invoices")
        
        flagged = [inv for inv in data if inv.flags]
        if flagged:
            lines.extend([
                "",
                "FLAGGED INVOICES",
                "-" * 40,
            ])
            for inv in flagged:
                lines.append(f"  {inv.invoice.invoice_number or 'Unknown'}: {', '.join(inv.flags)}")
        
        # If result provided, add rule statistics
        if result:
            lines.extend([
                "",
                "RULES TRIGGERED",
                "-" * 40,
            ])
            for rule, count in sorted(result.rules_triggered.items(), key=lambda x: -x[1]):
                lines.append(f"  {rule}: {count} times")
        
        lines.extend([
            "",
            "=" * 60,
            "END OF REPORT",
            "=" * 60,
        ])
        
        return "\n".join(lines)
    
    def save_summary_report(
        self,
        data: List[CategorizedInvoice],
        output_path: Union[str, Path],
        result: Optional[CategorizationResult] = None,
    ) -> Path:
        """Save summary report to a text file."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        report = self.generate_summary_report(data, result)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report)
        
        logger.info("Saved summary report to: %s", output_path)
        return output_path
