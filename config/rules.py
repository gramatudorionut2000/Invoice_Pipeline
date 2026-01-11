from typing import Dict, List, Any, Optional, Union
from dataclasses import dataclass, field
from enum import Enum
import json
from pathlib import Path


class Operator(str, Enum):
    """Comparison operators for rule conditions."""
    
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    GREATER_EQUAL = "greater_equal"
    LESS_EQUAL = "less_equal"
    BETWEEN = "between"
    IN = "in"
    NOT_IN = "not_in"
    REGEX_MATCH = "regex_match"
    IS_EMPTY = "is_empty"
    IS_NOT_EMPTY = "is_not_empty"


class LogicalOperator(str, Enum):
    """Logical operators for combining conditions."""
    
    AND = "and"
    OR = "or"


class ActionType(str, Enum):
    """Types of actions that can be performed by rules."""
    
    ASSIGN_CATEGORY = "assign_category"
    ADD_TAG = "add_tag"
    REMOVE_TAG = "remove_tag"
    SET_PRIORITY = "set_priority"
    SET_FLAG = "set_flag"
    ROUTE_TO_FOLDER = "route_to_folder"
    SET_FIELD = "set_field"
    ADD_NOTE = "add_note"


@dataclass
class Condition:
    """
    A single condition in a rule.
    
    Attributes:
        field: Field name to check (supports dot notation for nested fields)
        operator: Comparison operator
        value: Value to compare against
        case_sensitive: Whether string comparisons are case-sensitive
    """
    
    field: str
    operator: Operator
    value: Any = None
    case_sensitive: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "field": self.field,
            "operator": self.operator.value if isinstance(self.operator, Operator) else self.operator,
            "value": self.value,
            "case_sensitive": self.case_sensitive,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Condition":
        """Create from dictionary."""
        return cls(
            field=data["field"],
            operator=Operator(data["operator"]) if isinstance(data["operator"], str) else data["operator"],
            value=data.get("value"),
            case_sensitive=data.get("case_sensitive", False),
        )


@dataclass
class ConditionGroup:
    """
    A group of conditions combined with a logical operator.
    
    Attributes:
        conditions: List of conditions or nested condition groups
        logical_operator: How to combine the conditions (AND/OR)
    """
    
    conditions: List[Union[Condition, "ConditionGroup"]]
    logical_operator: LogicalOperator = LogicalOperator.AND
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "conditions": [
                c.to_dict() for c in self.conditions
            ],
            "logical_operator": self.logical_operator.value,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ConditionGroup":
        """Create from dictionary."""
        conditions = []
        for c in data.get("conditions", []):
            if "conditions" in c:
                conditions.append(cls.from_dict(c))
            else:
                conditions.append(Condition.from_dict(c))
        
        return cls(
            conditions=conditions,
            logical_operator=LogicalOperator(data.get("logical_operator", "and")),
        )


@dataclass
class Action:
    """
    An action to perform when a rule matches.
    
    Attributes:
        action_type: Type of action
        value: Value for the action (category name, tag, priority, etc.)
        params: Additional parameters for the action
    """
    
    action_type: ActionType
    value: Any
    params: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "action_type": self.action_type.value if isinstance(self.action_type, ActionType) else self.action_type,
            "value": self.value,
            "params": self.params,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Action":
        """Create from dictionary."""
        return cls(
            action_type=ActionType(data["action_type"]) if isinstance(data["action_type"], str) else data["action_type"],
            value=data["value"],
            params=data.get("params", {}),
        )


@dataclass
class Rule:
    """
    A categorization rule with conditions and actions.
    
    Attributes:
        name: Unique rule name
        description: Human-readable description
        priority: Rule priority (higher = evaluated first)
        enabled: Whether the rule is active
        conditions: Condition group for matching
        actions: Actions to perform when matched
        stop_processing: If True, stop evaluating further rules after match
    """
    
    name: str
    conditions: ConditionGroup
    actions: List[Action]
    description: str = ""
    priority: int = 0
    enabled: bool = True
    stop_processing: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "priority": self.priority,
            "enabled": self.enabled,
            "conditions": self.conditions.to_dict(),
            "actions": [a.to_dict() for a in self.actions],
            "stop_processing": self.stop_processing,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Rule":
        """Create from dictionary."""
        return cls(
            name=data["name"],
            description=data.get("description", ""),
            priority=data.get("priority", 0),
            enabled=data.get("enabled", True),
            conditions=ConditionGroup.from_dict(data["conditions"]),
            actions=[Action.from_dict(a) for a in data.get("actions", [])],
            stop_processing=data.get("stop_processing", False),
        )


@dataclass
class RuleSet:
    """
    A collection of categorization rules.
    
    Attributes:
        name: Rule set name
        description: Rule set description
        rules: List of rules
        default_category: Category for unmatched invoices
    """
    
    name: str
    rules: List[Rule]
    description: str = ""
    default_category: str = "uncategorized"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "rules": [r.to_dict() for r in self.rules],
            "default_category": self.default_category,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RuleSet":
        """Create from dictionary."""
        return cls(
            name=data["name"],
            description=data.get("description", ""),
            rules=[Rule.from_dict(r) for r in data.get("rules", [])],
            default_category=data.get("default_category", "uncategorized"),
        )
    
    def save_to_file(self, path: Union[str, Path]) -> None:
        """Save rule set to JSON file."""
        path = Path(path)
        with open(path, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)
    
    @classmethod
    def load_from_file(cls, path: Union[str, Path]) -> "RuleSet":
        """Load rule set from JSON file."""
        path = Path(path)
        with open(path, 'r') as f:
            data = json.load(f)
        return cls.from_dict(data)



DEFAULT_RULES: RuleSet = RuleSet(
    name="default_rules",
    description="Default invoice categorization rules",
    rules=[
        Rule(
            name="high_value_invoice",
            description="Flag invoices over $10,000 as high priority",
            priority=100,
            conditions=ConditionGroup(
                conditions=[
                    Condition(field="total_amount", operator=Operator.GREATER_THAN, value=10000)
                ]
            ),
            actions=[
                Action(ActionType.SET_PRIORITY, "high"),
                Action(ActionType.ADD_TAG, "high-value"),
                Action(ActionType.SET_FLAG, "review_required"),
            ]
        ),
        
        Rule(
            name="overdue_invoice",
            description="Flag invoices past due date",
            priority=90,
            conditions=ConditionGroup(
                conditions=[
                    Condition(field="is_overdue", operator=Operator.EQUALS, value=True)
                ]
            ),
            actions=[
                Action(ActionType.SET_PRIORITY, "urgent"),
                Action(ActionType.ADD_TAG, "overdue"),
                Action(ActionType.ROUTE_TO_FOLDER, "overdue"),
            ]
        ),
        
        Rule(
            name="office_supplies_category",
            description="Categorize office supply invoices",
            priority=50,
            conditions=ConditionGroup(
                conditions=[
                    Condition(field="primary_product_category", operator=Operator.EQUALS, value="office_supplies")
                ]
            ),
            actions=[
                Action(ActionType.ASSIGN_CATEGORY, "office_expenses"),
                Action(ActionType.ROUTE_TO_FOLDER, "office_supplies"),
            ]
        ),
        
        Rule(
            name="technology_category",
            description="Categorize technology purchases",
            priority=50,
            conditions=ConditionGroup(
                conditions=[
                    Condition(field="primary_product_category", operator=Operator.IN, 
                             value=["electronics", "computers", "software"])
                ]
            ),
            actions=[
                Action(ActionType.ASSIGN_CATEGORY, "technology"),
                Action(ActionType.ROUTE_TO_FOLDER, "technology"),
            ]
        ),
        
        Rule(
            name="services_category",
            description="Categorize professional services",
            priority=50,
            conditions=ConditionGroup(
                conditions=[
                    Condition(field="primary_product_category", operator=Operator.IN,
                             value=["services", "professional_services"])
                ]
            ),
            actions=[
                Action(ActionType.ASSIGN_CATEGORY, "professional_services"),
                Action(ActionType.ROUTE_TO_FOLDER, "services"),
            ]
        ),
        
        Rule(
            name="small_purchase",
            description="Tag small purchases under $100",
            priority=30,
            conditions=ConditionGroup(
                conditions=[
                    Condition(field="total_amount", operator=Operator.LESS_THAN, value=100)
                ]
            ),
            actions=[
                Action(ActionType.ADD_TAG, "small-purchase"),
                Action(ActionType.SET_PRIORITY, "low"),
            ]
        ),
        
        Rule(
            name="recurring_vendor_amazon",
            description="Tag Amazon purchases",
            priority=40,
            conditions=ConditionGroup(
                conditions=[
                    Condition(field="vendor_name", operator=Operator.CONTAINS, value="amazon")
                ]
            ),
            actions=[
                Action(ActionType.ADD_TAG, "amazon"),
                Action(ActionType.ADD_TAG, "recurring-vendor"),
            ]
        ),
        
        Rule(
            name="urgent_high_value_overdue",
            description="Urgent attention for high-value overdue invoices",
            priority=150,
            conditions=ConditionGroup(
                conditions=[
                    Condition(field="total_amount", operator=Operator.GREATER_THAN, value=5000),
                    Condition(field="is_overdue", operator=Operator.EQUALS, value=True),
                ],
                logical_operator=LogicalOperator.AND
            ),
            actions=[
                Action(ActionType.SET_PRIORITY, "critical"),
                Action(ActionType.ADD_TAG, "urgent-review"),
                Action(ActionType.SET_FLAG, "escalate"),
                Action(ActionType.ADD_NOTE, "High-value overdue invoice - immediate attention required"),
            ],
            stop_processing=True
        ),
    ],
    default_category="general"
)


def get_default_rules() -> RuleSet:
    """Get a copy of the default rule set."""
    return RuleSet.from_dict(DEFAULT_RULES.to_dict())


def create_simple_rule(
    name: str,
    field: str,
    operator: Operator,
    value: Any,
    category: str,
    tags: Optional[List[str]] = None,
    priority: int = 0,
) -> Rule:
    """
    Helper function to create simple categorization rules.
    
    Args:
        name: Rule name
        field: Field to check
        operator: Comparison operator
        value: Value to compare against
        category: Category to assign
        tags: Optional tags to add
        priority: Rule priority
        
    Returns:
        Rule object
    """
    actions = [Action(ActionType.ASSIGN_CATEGORY, category)]
    
    if tags:
        for tag in tags:
            actions.append(Action(ActionType.ADD_TAG, tag))
    
    return Rule(
        name=name,
        priority=priority,
        conditions=ConditionGroup(
            conditions=[Condition(field=field, operator=operator, value=value)]
        ),
        actions=actions,
    )
