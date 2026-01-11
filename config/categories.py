from typing import Dict, List, Optional, Set
from dataclasses import dataclass, field


@dataclass
class ProductCategory:
    """
    Definition of a product category.
    
    Attributes:
        name: Category name (unique identifier)
        display_name: Human-readable name
        keywords: List of keywords that identify this category
        parent: Optional parent category name for hierarchy
        children: List of child category names
        description: Category description
        aliases: Alternative names for the category
    """
    
    name: str
    display_name: str
    keywords: List[str] = field(default_factory=list)
    parent: Optional[str] = None
    children: List[str] = field(default_factory=list)
    description: str = ""
    aliases: List[str] = field(default_factory=list)
    
    def get_all_keywords(self) -> Set[str]:
        """Get all keywords including aliases, lowercased."""
        all_keywords = set(k.lower() for k in self.keywords)
        all_keywords.update(a.lower() for a in self.aliases)
        all_keywords.add(self.name.lower())
        all_keywords.add(self.display_name.lower())
        return all_keywords


DEFAULT_CATEGORIES: Dict[str, ProductCategory] = {
    "office_supplies": ProductCategory(
        name="office_supplies",
        display_name="Office Supplies",
        keywords=[
            "paper", "pen", "pencil", "stapler", "staples", "clips", "folder",
            "binder", "envelope", "tape", "scissors", "ruler", "eraser",
            "notebook", "notepad", "post-it", "sticky notes", "highlighter",
            "marker", "whiteboard", "cork board", "push pins", "rubber bands",
            "file", "labels", "index cards", "desk organizer", "letter tray"
        ],
        children=["writing_supplies", "paper_products", "desk_accessories"],
        description="General office supplies and stationery"
    ),
    
    "writing_supplies": ProductCategory(
        name="writing_supplies",
        display_name="Writing Supplies",
        keywords=[
            "pen", "pencil", "marker", "highlighter", "sharpie", "ballpoint",
            "gel pen", "fountain pen", "mechanical pencil", "colored pencil",
            "crayon", "chalk"
        ],
        parent="office_supplies",
        description="Pens, pencils, and writing instruments"
    ),
    
    "paper_products": ProductCategory(
        name="paper_products",
        display_name="Paper Products",
        keywords=[
            "paper", "copy paper", "printer paper", "cardstock", "letterhead",
            "legal pad", "notebook", "notepad", "sticky notes", "index cards",
            "envelope", "manila"
        ],
        parent="office_supplies",
        description="Paper and paper-based products"
    ),
    
    "electronics": ProductCategory(
        name="electronics",
        display_name="Electronics",
        keywords=[
            "computer", "laptop", "desktop", "monitor", "keyboard", "mouse",
            "printer", "scanner", "projector", "camera", "phone", "tablet",
            "charger", "cable", "adapter", "usb", "hdmi", "power strip",
            "surge protector", "battery", "speaker", "headphone", "microphone",
            "webcam", "router", "modem", "hard drive", "ssd", "ram", "memory"
        ],
        children=["computers", "peripherals", "accessories"],
        description="Electronic equipment and devices"
    ),
    
    "computers": ProductCategory(
        name="computers",
        display_name="Computers",
        keywords=[
            "laptop", "notebook", "desktop", "workstation", "pc", "mac",
            "macbook", "imac", "chromebook", "server", "dell", "hp", "lenovo",
            "acer", "asus", "microsoft surface"
        ],
        parent="electronics",
        description="Computers and workstations"
    ),
    
    "peripherals": ProductCategory(
        name="peripherals",
        display_name="Computer Peripherals",
        keywords=[
            "monitor", "display", "screen", "keyboard", "mouse", "trackpad",
            "printer", "scanner", "webcam", "microphone", "speaker", "headset",
            "docking station", "kvm"
        ],
        parent="electronics",
        description="Computer peripherals and accessories"
    ),
    
    "furniture": ProductCategory(
        name="furniture",
        display_name="Furniture",
        keywords=[
            "desk", "chair", "table", "cabinet", "shelf", "shelving", "bookcase",
            "filing cabinet", "credenza", "hutch", "workstation", "cubicle",
            "partition", "reception desk", "conference table", "standing desk",
            "ergonomic", "ottoman", "sofa", "couch", "armchair"
        ],
        children=["seating", "desks_tables", "storage_furniture"],
        description="Office and workplace furniture"
    ),
    
    "seating": ProductCategory(
        name="seating",
        display_name="Seating",
        keywords=[
            "chair", "office chair", "task chair", "executive chair", "stool",
            "ergonomic chair", "mesh chair", "leather chair", "guest chair",
            "folding chair", "conference chair"
        ],
        parent="furniture",
        description="Chairs and seating"
    ),
    
    "software": ProductCategory(
        name="software",
        display_name="Software",
        keywords=[
            "software", "license", "subscription", "saas", "microsoft office",
            "adobe", "antivirus", "windows", "macos", "linux", "cloud",
            "microsoft 365", "office 365", "google workspace", "slack",
            "zoom", "teams", "dropbox", "salesforce", "quickbooks"
        ],
        children=["productivity_software", "security_software"],
        description="Software licenses and subscriptions"
    ),
    
    "productivity_software": ProductCategory(
        name="productivity_software",
        display_name="Productivity Software",
        keywords=[
            "microsoft office", "office 365", "microsoft 365", "google workspace",
            "word", "excel", "powerpoint", "outlook", "adobe acrobat", "pdf",
            "project management", "asana", "monday", "trello", "notion"
        ],
        parent="software",
        description="Productivity and office software"
    ),
    
    "cleaning": ProductCategory(
        name="cleaning",
        display_name="Cleaning Supplies",
        keywords=[
            "cleaner", "disinfectant", "sanitizer", "soap", "detergent",
            "wipes", "paper towel", "tissue", "toilet paper", "trash bag",
            "garbage bag", "mop", "broom", "vacuum", "duster", "sponge",
            "bleach", "lysol", "clorox", "hand sanitizer"
        ],
        description="Cleaning supplies and janitorial products"
    ),
    
    "breakroom": ProductCategory(
        name="breakroom",
        display_name="Breakroom Supplies",
        keywords=[
            "coffee", "tea", "water", "cups", "plates", "napkins", "utensils",
            "creamer", "sugar", "sweetener", "snacks", "microwave", "refrigerator",
            "coffee maker", "keurig", "k-cup", "stirrers", "filters"
        ],
        description="Breakroom and kitchen supplies"
    ),
    
    "shipping": ProductCategory(
        name="shipping",
        display_name="Shipping & Packaging",
        keywords=[
            "box", "boxes", "shipping", "packing", "bubble wrap", "packing tape",
            "shipping label", "mailer", "padded envelope", "packing peanuts",
            "stretch wrap", "pallet", "corrugated", "cardboard"
        ],
        description="Shipping and packaging materials"
    ),
    
    "services": ProductCategory(
        name="services",
        display_name="Services",
        keywords=[
            "service", "consulting", "consulting fee", "professional services",
            "labor", "installation", "maintenance", "repair", "support",
            "training", "hourly", "retainer", "subscription service"
        ],
        children=["professional_services", "maintenance_services"],
        description="Professional and business services"
    ),
    
    "professional_services": ProductCategory(
        name="professional_services",
        display_name="Professional Services",
        keywords=[
            "consulting", "legal", "accounting", "audit", "advisory",
            "design", "development", "engineering", "marketing", "advertising"
        ],
        parent="services",
        description="Professional consulting and advisory services"
    ),
    
    "travel": ProductCategory(
        name="travel",
        display_name="Travel & Entertainment",
        keywords=[
            "travel", "flight", "airfare", "hotel", "lodging", "car rental",
            "uber", "lyft", "taxi", "parking", "mileage", "per diem",
            "meals", "entertainment", "conference", "registration"
        ],
        description="Travel and entertainment expenses"
    ),
    
    "unknown": ProductCategory(
        name="unknown",
        display_name="Uncategorized",
        keywords=[],
        description="Items that could not be automatically categorized"
    ),
}


def get_default_categories() -> Dict[str, ProductCategory]:
    """Get a copy of the default definitions."""
    return DEFAULT_CATEGORIES.copy()


def get_category(name: str) -> Optional[ProductCategory]:
    """Get a category by name."""
    return DEFAULT_CATEGORIES.get(name)


def get_category_tree() -> Dict[str, List[str]]:
    """
    Get the category hierarchy as a tree structure.
    
    Returns:
        Dictionary mapping parent categories to lists of children
    """
    tree = {"root": []}
    
    for name, category in DEFAULT_CATEGORIES.items():
        if category.parent is None and name != "unknown":
            tree["root"].append(name)
        
        if category.children:
            tree[name] = category.children
    
    return tree


def get_all_keywords() -> Dict[str, Set[str]]:
    """
    Get all keywords mapped to their categories.
    
    Returns:
        Dictionary mapping keywords to category names
    """
    keyword_map = {}
    
    for name, category in DEFAULT_CATEGORIES.items():
        for keyword in category.get_all_keywords():
            if keyword not in keyword_map:
                keyword_map[keyword] = set()
            keyword_map[keyword].add(name)
    
    return keyword_map
