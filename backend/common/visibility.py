# Which articles readers are allowed to see. Evaluated on every query, so no background job is needed to publish.
WINDOW = "make_interval(mins=>(SELECT (value#>>'{}')::int FROM settings WHERE key='review_window_minutes'))"


def released(alias):
    """Approved by an admin, or left alone for the whole review window."""
    return (f"({alias}.moderation_status='reviewed' OR ({alias}.moderation_status='published' "
            f"AND {alias}.collected_at <= now() - {WINDOW}))")


VISIBLE = ("a.duplicate_of IS NULL AND a.deleted_at IS NULL AND " + released("a") +
           " AND a.processing_status IN ('processed','unclassified')")
