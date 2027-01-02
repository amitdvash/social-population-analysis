from datetime import timedelta

# Its key in features.constants.FEATURES.
FEATURE_KEY = "update_notice"

CHECK_EVERY = timedelta(days=1)
# After a check that found nothing: GitHub may have been unreachable for a moment.
CHECK_AGAIN_AFTER = timedelta(hours=1)
