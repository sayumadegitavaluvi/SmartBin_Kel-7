from .all_latest_views import latest_all_bins
from django.urls import path
from .bin_views import list_bins, bin_detail
from .location_views import list_locations, location_detail
from .views import health_check, latest_bin_monitoring, receive_monitoring

from .clustering_daily_views import clustering_daily_preview
from .clustering_daily_public_views import daily_public_clustering
from .clustering_daily_admin_views import (
    clustering_daily_save,
    clustering_daily_publish,
    clustering_daily_snapshot,
    clustering_daily_history,
)



from .history_views import bin_history

from .clustering_readiness_views import clustering_readiness

from .clustering_live_status_views import clustering_history_status

from .clustering_overview_views import clustering_overview

from .auth_views import auth_me
from .clustering_public_views import clustering_public_overview

from .report_views import (
    submit_citizen_report,
    track_citizen_report,
)

from .report_internal_views import (
    internal_report_list,
    internal_report_detail,
)

from .report_internal_views import (
    internal_report_status,
    internal_report_review,
)

from .report_photo_views import internal_report_photo

from .collection_views import (
    collection_confirm,
    collection_history,
)

from .notification_views import (
    collection_notifications,
    collection_notification_read,
    collection_notifications_read_all,
)


urlpatterns = [
    path(
        "notifications/collections/read/",
        collection_notification_read,
        name="collection-notification-read",
    ),

    path(
        "notifications/collections/read-all/",
        collection_notifications_read_all,
        name="collection-notifications-read-all",
    ),

    path(
        "notifications/collections/",
        collection_notifications,
        name="collection-notifications",
    ),

    path(
        "collections/confirm/",
        collection_confirm,
        name="collection-confirm",
    ),

    path(
        "collections/history/",
        collection_history,
        name="collection-history",
    ),

    path(
        "clustering/daily-history/",
        clustering_daily_history,
        name="clustering-daily-history",
    ),

    path(
        "clustering/daily-snapshot/<int:run_id>/",
        clustering_daily_snapshot,
        name="clustering-daily-snapshot",
    ),

    path(
        "clustering/daily-publish/",
        clustering_daily_publish,
        name="clustering-daily-publish",
    ),

    path(
        "clustering/daily-save/",
        clustering_daily_save,
        name="clustering-daily-save",
    ),

    path(
        "reports/internal/<int:report_id>/photo/",
        internal_report_photo,
        name="report-internal-photo",
    ),
    path(
        "reports/internal/<int:report_id>/status/",
        internal_report_status,
        name="report-internal-status",
    ),
    path(
        "reports/internal/<int:report_id>/review/",
        internal_report_review,
        name="report-internal-review",
    ),

    path(
        "reports/internal/<int:report_id>/",
        internal_report_detail,
        name="report-internal-detail",
    ),
    path(
        "reports/internal/",
        internal_report_list,
        name="report-internal-list",
    ),
    path("reports/", submit_citizen_report, name="report-create"),
    path(
        "reports/track/<uuid:tracking_code>/",
        track_citizen_report,
        name="report-track",
    ),
    path("auth/me/", auth_me, name="auth-me"),
    path("clustering/public-overview/", clustering_public_overview, name="clustering-public-overview"),
    path("clustering/overview/", clustering_overview, name="clustering-overview"),
    path("clustering/history-status/<str:bin_identifier>/", clustering_history_status, name="clustering-history-status"),
    path("clustering/readiness/", clustering_readiness, name="clustering-readiness"),
    path("clustering/daily-preview/", clustering_daily_preview, name="clustering-daily-preview"),
    path(
        "clustering/daily-public/",
        daily_public_clustering,
        name="clustering-daily-public",
    ),
    path("bins/", list_bins, name="bin-list"),
    path("bins/latest/", latest_all_bins, name="latest-all-bins"),
    path("bins/<str:bin_identifier>/history/", bin_history, name="bin-history"),
    path("bins/<str:bin_identifier>/", bin_detail, name="bin-detail"),
    path("locations/", list_locations, name="location-list"),
    path("locations/<int:id_lokasi>/", location_detail, name="location-detail"),
    path("monitoring/", receive_monitoring, name="receive-monitoring"),
    path("bins/<str:bin_identifier>/latest/", latest_bin_monitoring, name="latest-bin-monitoring"),
    path('health/', health_check, name='health-check'),
]
