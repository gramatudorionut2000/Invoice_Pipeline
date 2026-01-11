import re
from typing import Dict, List, Optional, Set, Tuple, Any
from dataclasses import dataclass, field
from collections import defaultdict

try:
    from thefuzz import fuzz
    FUZZY_AVAILABLE = True
except ImportError:
    FUZZY_AVAILABLE = False

from ..config.categories import (
    ProductCategory,
    get_default_categories,

)
from ..parsing.text_parser import LineItem
from ..utils import logger


@dataclass
class ClassificationResult:
    """Result of classifying a single line item."""
    
    category: str
    category_display_name: str
    confidence: float
    matched_keywords: List[str] = field(default_factory=list)
    parent_category: Optional[str] = None
    is_fuzzy_match: bool = False
    alternative_categories: List[Tuple[str, float]] = field(default_factory=list)
    needs_review: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "category": self.category,
            "category_display_name": self.category_display_name,
            "confidence": self.confidence,
            "matched_keywords": self.matched_keywords,
            "parent_category": self.parent_category,
            "is_fuzzy_match": self.is_fuzzy_match,
            "alternative_categories": [
                {"category": cat, "confidence": conf}
                for cat, conf in self.alternative_categories
            ],
            "needs_review": self.needs_review,
        }


@dataclass
class ClassifiedLineItem:
    """A line item with its classification result."""
    
    line_item: LineItem
    classification: ClassificationResult
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "item": self.line_item.to_dict(),
            "classification": self.classification.to_dict(),
        }


@dataclass
class ClassificationSummary:
    """Summary of classification results for an invoice."""
    
    total_items: int = 0
    classified_items: int = 0
    unknown_items: int = 0
    needs_review_count: int = 0
    category_counts: Dict[str, int] = field(default_factory=dict)
    average_confidence: float = 0.0
    items_by_category: Dict[str, List[ClassifiedLineItem]] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "total_items": self.total_items,
            "classified_items": self.classified_items,
            "unknown_items": self.unknown_items,
            "needs_review_count": self.needs_review_count,
            "category_counts": self.category_counts,
            "average_confidence": self.average_confidence,
        }


class ProductClassifier:
    """
    Product classification engine for invoice line items.
    
    Classifies line items into product categories using keyword
    matching and optional fuzzy string matching.
    
    Attributes:
        categories: Dictionary of product categories
        keyword_index: Inverted index mapping keywords to categories
        min_confidence: Minimum confidence threshold for classification
        fuzzy_threshold: Minimum fuzzy match score (0-100)
        use_fuzzy: Whether to use fuzzy matching
    """
    
    def __init__(
        self,
        categories: Optional[Dict[str, ProductCategory]] = None,
        min_confidence: float = 0.5,
        fuzzy_threshold: int = 80,
        use_fuzzy: bool = True,
    ):
        """
        Initialize the classifier.
        
        Args:
            categories: Custom category definitions (uses defaults if None)
            min_confidence: Minimum confidence to accept a classification
            fuzzy_threshold: Minimum fuzzy match score (0-100)
            use_fuzzy: Enable fuzzy string matching
        """
        self.categories = categories or get_default_categories()
        self.min_confidence = min_confidence
        self.fuzzy_threshold = fuzzy_threshold
        self.use_fuzzy = use_fuzzy and FUZZY_AVAILABLE
        
        if use_fuzzy and not FUZZY_AVAILABLE:
            logger.warning(
                "Fuzzy matching requested but fuzzywuzzy not installed. "
                "Install with: pip install fuzzywuzzy python-Levenshtein"
            )
        
        # Build keyword index
        self._build_keyword_index()
        
        logger.info(
            "ProductClassifier initialized with %d categories, %d keywords",
            len(self.categories),
            len(self.keyword_index)
        )
    
    def _build_keyword_index(self) -> None:
        """Build inverted index from keywords to categories."""
        self.keyword_index: Dict[str, Set[str]] = defaultdict(set)
        
        for name, category in self.categories.items():
            for keyword in category.get_all_keywords():
                keyword_lower = keyword.lower().strip()
                if keyword_lower:
                    self.keyword_index[keyword_lower].add(name)
    
    def _normalize_text(self, text: str) -> str:
        """Normalize text for matching."""
        # Convert to lowercase
        text = text.lower()
        # Remove special characters except spaces and hyphens
        text = re.sub(r'[^\w\s\-]', ' ', text)
        # Normalize whitespace
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    def _tokenize(self, text: str) -> List[str]:
        """Split text into tokens for matching."""
        normalized = self._normalize_text(text)
        # Split on whitespace and hyphens
        tokens = re.split(r'[\s\-]+', normalized)
        return [t for t in tokens if len(t) >= 2]
    
    def _get_ngrams(self, tokens: List[str], n: int = 2) -> List[str]:
        """Generate n-grams from tokens."""
        if len(tokens) < n:
            return [' '.join(tokens)]
        
        ngrams = []
        for i in range(len(tokens) - n + 1):
            ngrams.append(' '.join(tokens[i:i+n]))
        return ngrams
    
    def _exact_keyword_match(
        self, 
        text: str
    ) -> Dict[str, List[Tuple[str, float]]]:
        """
        Find exact keyword matches in text.
        
        Args:
            text: Text to search
            
        Returns:
            Dictionary mapping categories to list of (keyword, score) tuples
        """
        normalized = self._normalize_text(text)
        tokens = self._tokenize(text)
        matches: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
        
        # Check single keywords
        for keyword, categories in self.keyword_index.items():
            if keyword in normalized:
                # Calculate score based on keyword length and position
                # Longer keywords get higher scores
                base_score = min(1.0, len(keyword) / 10.0 + 0.5)
                
                # Boost for exact word boundary match
                pattern = r'\b' + re.escape(keyword) + r'\b'
                if re.search(pattern, normalized):
                    base_score = min(1.0, base_score + 0.2)
                
                for category in categories:
                    matches[category].append((keyword, base_score))
        
        # Check bigrams for multi-word keywords
        bigrams = self._get_ngrams(tokens, 2)
        for bigram in bigrams:
            if bigram in self.keyword_index:
                categories = self.keyword_index[bigram]
                for category in categories:
                    matches[category].append((bigram, 0.9))  # Multi-word matches score high
        
        return matches
    
    def _fuzzy_keyword_match(
        self, 
        text: str
    ) -> Dict[str, List[Tuple[str, float]]]:
        """
        Find fuzzy keyword matches in text.
        
        Args:
            text: Text to search
            
        Returns:
            Dictionary mapping categories to list of (keyword, score) tuples
        """
        if not self.use_fuzzy:
            return {}
        
        normalized = self._normalize_text(text)
        tokens = self._tokenize(text)
        matches: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
        
        # Check each keyword against each token
        for keyword, categories in self.keyword_index.items():
            keyword_tokens = keyword.split()
            
            # Single word keywords: match against individual tokens
            if len(keyword_tokens) == 1:
                for token in tokens:
                    ratio = fuzz.ratio(token, keyword)
                    if ratio >= self.fuzzy_threshold:
                        score = ratio / 100.0 * 0.8  # Fuzzy matches capped at 0.8
                        for category in categories:
                            matches[category].append((keyword, score))
                        break
            
            # Multi-word keywords: match against full text
            else:
                ratio = fuzz.partial_ratio(keyword, normalized)
                if ratio >= self.fuzzy_threshold:
                    score = ratio / 100.0 * 0.7  # Multi-word fuzzy matches capped lower
                    for category in categories:
                        matches[category].append((keyword, score))
        
        return matches
    
    def _calculate_category_scores(
        self,
        exact_matches: Dict[str, List[Tuple[str, float]]],
        fuzzy_matches: Dict[str, List[Tuple[str, float]]],
    ) -> List[Tuple[str, float, List[str], bool]]:
        """
        Calculate final scores for each category.
        
        Returns:
            List of (category, score, matched_keywords, is_fuzzy) tuples
        """
        category_scores: Dict[str, Tuple[float, List[str], bool]] = {}
        
        # Process exact matches (higher priority)
        for category, keyword_matches in exact_matches.items():
            if keyword_matches:
                # Combine scores: use max + bonus for multiple matches
                scores = [score for _, score in keyword_matches]
                keywords = [kw for kw, _ in keyword_matches]
                
                max_score = max(scores)
                # Bonus for multiple keyword matches
                multi_match_bonus = min(0.15, len(keyword_matches) * 0.05)
                final_score = min(1.0, max_score + multi_match_bonus)
                
                category_scores[category] = (final_score, keywords, False)
        
        # Process fuzzy matches (only for categories not already matched)
        for category, keyword_matches in fuzzy_matches.items():
            if category not in category_scores and keyword_matches:
                scores = [score for _, score in keyword_matches]
                keywords = [kw for kw, _ in keyword_matches]
                
                max_score = max(scores)
                category_scores[category] = (max_score, keywords, True)
        
        # Sort by score descending
        results = [
            (cat, score, keywords, is_fuzzy)
            for cat, (score, keywords, is_fuzzy) in category_scores.items()
        ]
        results.sort(key=lambda x: x[1], reverse=True)
        
        return results
    
    def classify_item(self, item: LineItem) -> ClassificationResult:
        """
        Classify a single line item.
        
        Args:
            item: LineItem to classify
            
        Returns:
            ClassificationResult with category and confidence
        """
        text = item.description
        
        if not text or len(text.strip()) < 2:
            return ClassificationResult(
                category="unknown",
                category_display_name="Uncategorized",
                confidence=0.0,
                needs_review=True
            )
        
        # Get matches
        exact_matches = self._exact_keyword_match(text)
        fuzzy_matches = self._fuzzy_keyword_match(text) if self.use_fuzzy else {}
        
        # Calculate scores
        scored_categories = self._calculate_category_scores(exact_matches, fuzzy_matches)
        
        if not scored_categories:
            return ClassificationResult(
                category="unknown",
                category_display_name="Uncategorized",
                confidence=0.0,
                needs_review=True
            )
        
        # Get best match
        best_category, best_score, matched_keywords, is_fuzzy = scored_categories[0]
        
        # Check confidence threshold
        if best_score < self.min_confidence:
            return ClassificationResult(
                category="unknown",
                category_display_name="Uncategorized",
                confidence=best_score,
                matched_keywords=matched_keywords,
                is_fuzzy_match=is_fuzzy,
                alternative_categories=[(cat, score) for cat, score, _, _ in scored_categories[:3]],
                needs_review=True
            )
        
        # Get category details
        category_obj = self.categories.get(best_category)
        display_name = category_obj.display_name if category_obj else best_category
        parent = category_obj.parent if category_obj else None
        
        # Determine if needs review
        needs_review = (
            best_score < 0.7 or
            is_fuzzy or
            (len(scored_categories) > 1 and scored_categories[1][1] > best_score * 0.9)
        )
        
        return ClassificationResult(
            category=best_category,
            category_display_name=display_name,
            confidence=best_score,
            matched_keywords=matched_keywords,
            parent_category=parent,
            is_fuzzy_match=is_fuzzy,
            alternative_categories=[(cat, score) for cat, score, _, _ in scored_categories[1:4]],
            needs_review=needs_review
        )
    
    def classify_items(
        self, 
        items: List[LineItem]
    ) -> Tuple[List[ClassifiedLineItem], ClassificationSummary]:
        """
        Classify multiple line items.
        
        Args:
            items: List of LineItems to classify
            
        Returns:
            Tuple of (classified items list, summary statistics)
        """
        classified_items = []
        summary = ClassificationSummary(total_items=len(items))
        
        for item in items:
            result = self.classify_item(item)
            classified = ClassifiedLineItem(line_item=item, classification=result)
            classified_items.append(classified)
            
            # Update summary
            if result.category != "unknown":
                summary.classified_items += 1
            else:
                summary.unknown_items += 1
            
            if result.needs_review:
                summary.needs_review_count += 1
            
            # Count by category
            if result.category not in summary.category_counts:
                summary.category_counts[result.category] = 0
            summary.category_counts[result.category] += 1
            
            # Group by category
            if result.category not in summary.items_by_category:
                summary.items_by_category[result.category] = []
            summary.items_by_category[result.category].append(classified)
        
        # Calculate average confidence
        if classified_items:
            total_confidence = sum(c.classification.confidence for c in classified_items)
            summary.average_confidence = total_confidence / len(classified_items)
        
        logger.info(
            "Classified %d items: %d categorized, %d unknown, %d need review",
            summary.total_items,
            summary.classified_items,
            summary.unknown_items,
            summary.needs_review_count
        )
        
        return classified_items, summary
    
    def add_category(self, category: ProductCategory) -> None:
        """
        Add a new product category.
        
        Args:
            category: ProductCategory to add
        """
        self.categories[category.name] = category
        
        # Update keyword index
        for keyword in category.get_all_keywords():
            keyword_lower = keyword.lower().strip()
            if keyword_lower:
                self.keyword_index[keyword_lower].add(category.name)
        
        logger.info("Added category: %s with %d keywords", 
                   category.name, len(category.keywords))
    
    def add_keywords_to_category(
        self, 
        category_name: str, 
        keywords: List[str]
    ) -> bool:
        """
        Add keywords to an existing category.
        
        Args:
            category_name: Name of the category
            keywords: Keywords to add
            
        Returns:
            True if successful, False if category not found
        """
        if category_name not in self.categories:
            logger.warning("Category not found: %s", category_name)
            return False
        
        category = self.categories[category_name]
        category.keywords.extend(keywords)
        
        # Update index
        for keyword in keywords:
            keyword_lower = keyword.lower().strip()
            if keyword_lower:
                self.keyword_index[keyword_lower].add(category_name)
        
        logger.info("Added %d keywords to category: %s", len(keywords), category_name)
        return True
    
    def get_category_hierarchy(self) -> Dict[str, Any]:
        """
        Get the category hierarchy as a nested structure.
        
        Returns:
            Nested dictionary representing the hierarchy
        """
        def build_tree(category_name: str) -> Dict[str, Any]:
            category = self.categories.get(category_name)
            if not category:
                return {"name": category_name}
            
            node = {
                "name": category.name,
                "display_name": category.display_name,
                "keyword_count": len(category.keywords),
            }
            
            if category.children:
                node["children"] = [
                    build_tree(child) for child in category.children
                    if child in self.categories
                ]
            
            return node
        
        # Find root categories (no parent)
        roots = [
            name for name, cat in self.categories.items()
            if cat.parent is None and name != "unknown"
        ]
        
        return {
            "categories": [build_tree(root) for root in roots],
            "uncategorized": build_tree("unknown")
        }
    
    def suggest_category(self, text: str, top_n: int = 3) -> List[Tuple[str, float]]:
        """
        Suggest categories for a text string without creating a LineItem.
        
        Args:
            text: Description text to classify
            top_n: Number of suggestions to return
            
        Returns:
            List of (category_name, confidence) tuples
        """
        item = LineItem(description=text)
        result = self.classify_item(item)
        
        suggestions = [(result.category, result.confidence)]
        suggestions.extend(result.alternative_categories[:top_n-1])
        
        return suggestions[:top_n]
    
    def get_items_for_review(
        self, 
        classified_items: List[ClassifiedLineItem]
    ) -> List[ClassifiedLineItem]:
        """
        Get items that need manual review.
        
        Args:
            classified_items: List of classified items
            
        Returns:
            Items flagged for review
        """
        return [
            item for item in classified_items
            if item.classification.needs_review
        ]
