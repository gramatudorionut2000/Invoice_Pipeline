import re
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Any, Optional, Set
from dataclasses import dataclass, field
from ..config.rules import (
    Rule,
    RuleSet,
    Condition,
    ConditionGroup,
    Action,
    Operator,
    LogicalOperator,
    ActionType,
    get_default_rules,
)
from ..parsing.text_parser import ParsedInvoice
from ..classification.product_classifier import ClassificationSummary, ClassifiedLineItem
from ..utils import logger


@dataclass
class CategorizedInvoice:
    """
    An invoice with categorization results applied.
    
    Attributes:
        invoice: The original parsed invoice
        category: Assigned category
        tags: Set of tags applied
        priority: Priority level
        flags: Set of flags
        folder: Target folder/route
        notes: List of notes added
        custom_fields: Additional fields set by rules
        matched_rules: List of rules that matched
        classification_summary: Product classification summary if available
    """
    
    invoice: ParsedInvoice
    category: str = "uncategorized"
    tags: Set[str] = field(default_factory=set)
    priority: str = "normal"
    flags: Set[str] = field(default_factory=set)
    folder: Optional[str] = None
    notes: List[str] = field(default_factory=list)
    custom_fields: Dict[str, Any] = field(default_factory=dict)
    matched_rules: List[str] = field(default_factory=list)
    classification_summary: Optional[ClassificationSummary] = None
    classified_items: Optional[List[ClassifiedLineItem]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "invoice": self.invoice.to_dict(),
            "categorization": {
                "category": self.category,
                "tags": list(self.tags),
                "priority": self.priority,
                "flags": list(self.flags),
                "folder": self.folder,
                "notes": self.notes,
                "custom_fields": self.custom_fields,
                "matched_rules": self.matched_rules,
            },
            "classification_summary": self.classification_summary.to_dict() if self.classification_summary else None,
        }


@dataclass 
class CategorizationResult:
    """Summary of categorization for a batch of invoices."""
    
    total_invoices: int = 0
    categorized_count: int = 0
    uncategorized_count: int = 0
    category_distribution: Dict[str, int] = field(default_factory=dict)
    tag_distribution: Dict[str, int] = field(default_factory=dict)
    priority_distribution: Dict[str, int] = field(default_factory=dict)
    rules_triggered: Dict[str, int] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "total_invoices": self.total_invoices,
            "categorized_count": self.categorized_count,
            "uncategorized_count": self.uncategorized_count,
            "category_distribution": self.category_distribution,
            "tag_distribution": self.tag_distribution,
            "priority_distribution": self.priority_distribution,
            "rules_triggered": self.rules_triggered,
        }


class CategorizationEngine:
    """
    Rule-based categorization engine for processed invoices.
    
    Evaluates invoices against a set of configurable rules to assign
    categories, tags, priorities, and other metadata.
    
    Attributes:
        rule_set: The rule set to use for categorization
    """
    
    def __init__(
        self,
        rule_set: Optional[RuleSet] = None,
        rules_file: Optional[str] = None,
    ):
        """
        Initialize the categorization engine.
        
        Args:
            rule_set: RuleSet to use (uses defaults if not provided)
            rules_file: Path to JSON rules file (alternative to rule_set)
        """
        if rules_file:
            self.rule_set = RuleSet.load_from_file(rules_file)
        elif rule_set:
            self.rule_set = rule_set
        else:
            self.rule_set = get_default_rules()
        
        # Sort rules by priority (descending)
        self.rule_set.rules.sort(key=lambda r: r.priority, reverse=True)
        
        logger.info(
            "CategorizationEngine initialized with %d rules",
            len(self.rule_set.rules)
        )
    
    # =========================================================================
    # Condition Evaluation
    # =========================================================================
    
    def _get_field_value(
        self, 
        data: Dict[str, Any], 
        field_path: str
    ) -> Any:
        """
        Get a field value from nested data using dot notation.
        
        Args:
            data: Data dictionary
            field_path: Field path (e.g., "vendor.name" or "total_amount")
            
        Returns:
            Field value or None if not found
        """
        parts = field_path.split(".")
        value = data
        
        for part in parts:
            if isinstance(value, dict):
                value = value.get(part)
            elif hasattr(value, part):
                value = getattr(value, part)
            else:
                return None
            
            if value is None:
                return None
        
        return value
    
    def _normalize_value(self, value: Any) -> Any:
        """Normalize a value for comparison."""
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            return value.strip()
        return value
    
    def _evaluate_condition(
        self, 
        condition: Condition, 
        data: Dict[str, Any]
    ) -> bool:
        """
        Evaluate a single condition against invoice data.
        
        Args:
            condition: Condition to evaluate
            data: Invoice data dictionary
            
        Returns:
            True if condition is satisfied
        """
        field_value = self._get_field_value(data, condition.field)
        field_value = self._normalize_value(field_value)
        compare_value = self._normalize_value(condition.value)
        
        # Handle string case sensitivity
        if isinstance(field_value, str) and not condition.case_sensitive:
            field_value = field_value.lower()
        if isinstance(compare_value, str) and not condition.case_sensitive:
            compare_value = compare_value.lower()
        
        operator = condition.operator
        
        try:
            if operator == Operator.EQUALS:
                return field_value == compare_value
            
            elif operator == Operator.NOT_EQUALS:
                return field_value != compare_value
            
            elif operator == Operator.CONTAINS:
                if field_value is None:
                    return False
                if isinstance(field_value, str):
                    return compare_value in field_value
                if isinstance(field_value, (list, set)):
                    return compare_value in field_value
                return False
            
            elif operator == Operator.NOT_CONTAINS:
                if field_value is None:
                    return True
                if isinstance(field_value, str):
                    return compare_value not in field_value
                if isinstance(field_value, (list, set)):
                    return compare_value not in field_value
                return True
            
            elif operator == Operator.STARTS_WITH:
                if not isinstance(field_value, str):
                    return False
                return field_value.startswith(compare_value)
            
            elif operator == Operator.ENDS_WITH:
                if not isinstance(field_value, str):
                    return False
                return field_value.endswith(compare_value)
            
            elif operator == Operator.GREATER_THAN:
                if field_value is None:
                    return False
                return field_value > compare_value
            
            elif operator == Operator.LESS_THAN:
                if field_value is None:
                    return False
                return field_value < compare_value
            
            elif operator == Operator.GREATER_EQUAL:
                if field_value is None:
                    return False
                return field_value >= compare_value
            
            elif operator == Operator.LESS_EQUAL:
                if field_value is None:
                    return False
                return field_value <= compare_value
            
            elif operator == Operator.BETWEEN:
                if field_value is None or not isinstance(compare_value, (list, tuple)):
                    return False
                if len(compare_value) != 2:
                    return False
                return compare_value[0] <= field_value <= compare_value[1]
            
            elif operator == Operator.IN:
                if not isinstance(compare_value, (list, tuple, set)):
                    return False
                # Handle case insensitivity for list comparison
                if isinstance(field_value, str) and not condition.case_sensitive:
                    compare_list = [v.lower() if isinstance(v, str) else v for v in compare_value]
                    return field_value in compare_list
                return field_value in compare_value
            
            elif operator == Operator.NOT_IN:
                if not isinstance(compare_value, (list, tuple, set)):
                    return True
                if isinstance(field_value, str) and not condition.case_sensitive:
                    compare_list = [v.lower() if isinstance(v, str) else v for v in compare_value]
                    return field_value not in compare_list
                return field_value not in compare_value
            
            elif operator == Operator.REGEX_MATCH:
                if not isinstance(field_value, str):
                    return False
                flags = 0 if condition.case_sensitive else re.IGNORECASE
                return bool(re.search(compare_value, field_value, flags))
            
            elif operator == Operator.IS_EMPTY:
                return field_value is None or field_value == "" or field_value == []
            
            elif operator == Operator.IS_NOT_EMPTY:
                return field_value is not None and field_value != "" and field_value != []
            
            else:
                logger.warning("Unknown operator: %s", operator)
                return False
                
        except Exception as e:
            logger.debug("Condition evaluation error: %s", e)
            return False
    
    def _evaluate_condition_group(
        self, 
        group: ConditionGroup, 
        data: Dict[str, Any]
    ) -> bool:
        """
        Evaluate a group of conditions.
        
        Args:
            group: Condition group to evaluate
            data: Invoice data dictionary
            
        Returns:
            True if condition group is satisfied
        """
        if not group.conditions:
            return True
        
        results = []
        for condition in group.conditions:
            if isinstance(condition, ConditionGroup):
                result = self._evaluate_condition_group(condition, data)
            else:
                result = self._evaluate_condition(condition, data)
            results.append(result)
        
        if group.logical_operator == LogicalOperator.AND:
            return all(results)
        else:  # OR
            return any(results)
    
    def _evaluate_rule(self, rule: Rule, data: Dict[str, Any]) -> bool:
        """
        Evaluate if a rule matches the invoice data.
        
        Args:
            rule: Rule to evaluate
            data: Invoice data dictionary
            
        Returns:
            True if rule conditions are satisfied
        """
        if not rule.enabled:
            return False
        
        return self._evaluate_condition_group(rule.conditions, data)
    
    # =========================================================================
    # Action Execution
    # =========================================================================
    
    def _execute_action(
        self, 
        action: Action, 
        categorized: CategorizedInvoice
    ) -> None:
        """
        Execute a single action on a categorized invoice.
        
        Args:
            action: Action to execute
            categorized: CategorizedInvoice to modify
        """
        action_type = action.action_type
        value = action.value
        
        if action_type == ActionType.ASSIGN_CATEGORY:
            categorized.category = value
        
        elif action_type == ActionType.ADD_TAG:
            categorized.tags.add(value)
        
        elif action_type == ActionType.REMOVE_TAG:
            categorized.tags.discard(value)
        
        elif action_type == ActionType.SET_PRIORITY:
            categorized.priority = value
        
        elif action_type == ActionType.SET_FLAG:
            categorized.flags.add(value)
        
        elif action_type == ActionType.ROUTE_TO_FOLDER:
            categorized.folder = value
        
        elif action_type == ActionType.SET_FIELD:
            field_name = action.params.get("field_name", value)
            field_value = action.params.get("field_value", value)
            categorized.custom_fields[field_name] = field_value
        
        elif action_type == ActionType.ADD_NOTE:
            categorized.notes.append(value)
        
        else:
            logger.warning("Unknown action type: %s", action_type)
    
    def _execute_rule_actions(
        self, 
        rule: Rule, 
        categorized: CategorizedInvoice
    ) -> None:
        """
        Execute all actions for a matched rule.
        
        Args:
            rule: Matched rule
            categorized: CategorizedInvoice to modify
        """
        for action in rule.actions:
            self._execute_action(action, categorized)
        
        categorized.matched_rules.append(rule.name)
    
    # =========================================================================
    # Main Categorization Methods
    # =========================================================================
    
    def _prepare_invoice_data(
        self, 
        invoice: ParsedInvoice,
        classification_summary: Optional[ClassificationSummary] = None,
    ) -> Dict[str, Any]:
        """
        Prepare invoice data for rule evaluation.
        
        Flattens the invoice into a dictionary suitable for field access.
        """
        data = invoice.to_dict()
        
        # Add computed fields
        data["has_line_items"] = len(invoice.line_items) > 0
        data["line_item_count"] = len(invoice.line_items)
        
        # Check if overdue
        if invoice.due_date:
            data["is_overdue"] = invoice.due_date < datetime.now()
            data["days_until_due"] = (invoice.due_date - datetime.now()).days
        else:
            data["is_overdue"] = False
            data["days_until_due"] = None
        
        # Add classification data if available
        if classification_summary:
            data["classification_summary"] = classification_summary.to_dict()
            
            # Add primary product category (most common)
            if classification_summary.category_counts:
                primary_category = max(
                    classification_summary.category_counts.items(),
                    key=lambda x: x[1]
                )[0]
                data["primary_product_category"] = primary_category
            else:
                data["primary_product_category"] = "unknown"
            
            data["has_unknown_items"] = classification_summary.unknown_items > 0
            data["needs_classification_review"] = classification_summary.needs_review_count > 0
        
        return data
    
    def categorize(
        self,
        invoice: ParsedInvoice,
        classification_summary: Optional[ClassificationSummary] = None,
        classified_items: Optional[List[ClassifiedLineItem]] = None,
    ) -> CategorizedInvoice:
        """
        Categorize a single invoice using the rule set.
        
        Args:
            invoice: Parsed invoice to categorize
            classification_summary: Optional product classification summary
            classified_items: Optional list of classified line items
            
        Returns:
            CategorizedInvoice with rules applied
        """
        categorized = CategorizedInvoice(
            invoice=invoice,
            category=self.rule_set.default_category,
            classification_summary=classification_summary,
            classified_items=classified_items,
        )
        
        # Prepare data for rule evaluation
        data = self._prepare_invoice_data(invoice, classification_summary)
        
        # Evaluate rules in priority order
        for rule in self.rule_set.rules:
            if self._evaluate_rule(rule, data):
                logger.debug("Rule matched: %s", rule.name)
                self._execute_rule_actions(rule, categorized)
                
                if rule.stop_processing:
                    logger.debug("Stopping rule processing (stop_processing=True)")
                    break
        
        logger.info(
            "Categorized invoice %s: category=%s, tags=%s, priority=%s",
            invoice.invoice_number or "unknown",
            categorized.category,
            list(categorized.tags),
            categorized.priority
        )
        
        return categorized
    
    def categorize_batch(
        self,
        invoices: List[ParsedInvoice],
        classification_summaries: Optional[List[ClassificationSummary]] = None,
    ) -> tuple[List[CategorizedInvoice], CategorizationResult]:
        """
        Categorize multiple invoices.
        
        Args:
            invoices: List of parsed invoices
            classification_summaries: Optional list of classification summaries
            
        Returns:
            Tuple of (categorized invoices, summary result)
        """
        categorized_invoices = []
        result = CategorizationResult(total_invoices=len(invoices))
        
        for i, invoice in enumerate(invoices):
            summary = classification_summaries[i] if classification_summaries and i < len(classification_summaries) else None
            
            categorized = self.categorize(invoice, summary)
            categorized_invoices.append(categorized)
            
            # Update result statistics
            if categorized.category != self.rule_set.default_category:
                result.categorized_count += 1
            else:
                result.uncategorized_count += 1
            
            # Category distribution
            if categorized.category not in result.category_distribution:
                result.category_distribution[categorized.category] = 0
            result.category_distribution[categorized.category] += 1
            
            # Tag distribution
            for tag in categorized.tags:
                if tag not in result.tag_distribution:
                    result.tag_distribution[tag] = 0
                result.tag_distribution[tag] += 1
            
            # Priority distribution
            if categorized.priority not in result.priority_distribution:
                result.priority_distribution[categorized.priority] = 0
            result.priority_distribution[categorized.priority] += 1
            
            # Rules triggered
            for rule_name in categorized.matched_rules:
                if rule_name not in result.rules_triggered:
                    result.rules_triggered[rule_name] = 0
                result.rules_triggered[rule_name] += 1
        
        logger.info(
            "Batch categorization complete: %d invoices, %d categorized, %d uncategorized",
            result.total_invoices,
            result.categorized_count,
            result.uncategorized_count
        )
        
        return categorized_invoices, result
    
    # =========================================================================
    # Rule Management
    # =========================================================================
    
    def add_rule(self, rule: Rule) -> None:
        """
        Add a new rule to the rule set.
        
        Args:
            rule: Rule to add
        """
        self.rule_set.rules.append(rule)
        # Re-sort by priority
        self.rule_set.rules.sort(key=lambda r: r.priority, reverse=True)
        logger.info("Added rule: %s (priority=%d)", rule.name, rule.priority)
    
    def remove_rule(self, rule_name: str) -> bool:
        """
        Remove a rule by name.
        
        Args:
            rule_name: Name of the rule to remove
            
        Returns:
            True if rule was found and removed
        """
        original_count = len(self.rule_set.rules)
        self.rule_set.rules = [r for r in self.rule_set.rules if r.name != rule_name]
        
        if len(self.rule_set.rules) < original_count:
            logger.info("Removed rule: %s", rule_name)
            return True
        return False
    
    def enable_rule(self, rule_name: str) -> bool:
        """Enable a rule by name."""
        for rule in self.rule_set.rules:
            if rule.name == rule_name:
                rule.enabled = True
                logger.info("Enabled rule: %s", rule_name)
                return True
        return False
    
    def disable_rule(self, rule_name: str) -> bool:
        """Disable a rule by name."""
        for rule in self.rule_set.rules:
            if rule.name == rule_name:
                rule.enabled = False
                logger.info("Disabled rule: %s", rule_name)
                return True
        return False
    
    def get_rules(self) -> List[Rule]:
        """Get all rules in priority order."""
        return self.rule_set.rules.copy()
    
    def save_rules(self, path: str) -> None:
        """Save current rule set to a JSON file."""
        self.rule_set.save_to_file(path)
        logger.info("Saved rules to: %s", path)
    
    def load_rules(self, path: str) -> None:
        """Load rule set from a JSON file."""
        self.rule_set = RuleSet.load_from_file(path)
        self.rule_set.rules.sort(key=lambda r: r.priority, reverse=True)
        logger.info("Loaded %d rules from: %s", len(self.rule_set.rules), path)
