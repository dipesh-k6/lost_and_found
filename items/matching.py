import re
from .models import Item

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "was", "were", "are",
    "have", "has", "had", "not", "but", "near", "around", "inside", "outside",
    "lost", "found", "item", "very", "some", "my", "your", "our", "its", "into",
}


def _extract_keywords(text):
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {t for t in tokens if len(t) >= 3 and t not in STOPWORDS}


def score_match(source_item, candidate_item):
    """Returns (score_0_to_100, list_of_reasons) between opposite-type items."""
    score = 0
    reasons = []

    if source_item.category_id == candidate_item.category_id:
        score += 40
        reasons.append("Same category")

    if source_item.district.strip().lower() == candidate_item.district.strip().lower():
        score += 20
        reasons.append("Same district")

    if source_item.city.strip().lower() == candidate_item.city.strip().lower():
        score += 15
        reasons.append("Same city")

    day_diff = abs((source_item.date - candidate_item.date).days)
    if day_diff <= 3:
        score += 10
        reasons.append("Within 3 days")
    elif day_diff <= 7:
        score += 6
        reasons.append("Within 7 days")
    elif day_diff <= 30:
        score += 3
        reasons.append("Within 30 days")

    src_words = _extract_keywords(f"{source_item.title} {source_item.description}")
    cand_words = _extract_keywords(f"{candidate_item.title} {candidate_item.description}")
    if src_words and cand_words:
        common = src_words & cand_words
        if common:
            union = src_words | cand_words
            overlap_ratio = len(common) / len(union)
            kw_points = round(min(15, overlap_ratio * 30))
            if kw_points > 0:
                score += kw_points
                reasons.append(f"{len(common)} matching keyword{'s' if len(common) != 1 else ''}")

    return min(score, 100), reasons


def find_potential_matches(item, viewer=None, limit=6, min_score=25):
    """Finds active opposite-type items that likely match `item`."""
    opposite_type = "lost" if item.type == "found" else "found"
    qs = (
        Item.objects.filter(type=opposite_type, status="active")
        .exclude(pk=item.pk)
        .select_related("category", "user")
        .prefetch_related("images")
    )
    if viewer is not None and viewer.is_authenticated:
        qs = qs.exclude(blocked_users__user=viewer)

    matches = []
    for candidate in qs:
        score, reasons = score_match(item, candidate)
        if score >= min_score:
            matches.append({"item": candidate, "score": score, "reasons": reasons})

    matches.sort(key=lambda m: (-m["score"], -m["item"].date.toordinal()))
    return matches[:limit]
