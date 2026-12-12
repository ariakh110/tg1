from rest_framework.routers import DefaultRouter
from django.urls import path

from .contact_card_api import ContactCardTelegramWebhook, CustomerContactCardView

from .performance_calendar import (
    ApprovePerformanceRewardView, PerformanceCalendarTaskView, PerformanceCalendarView, PerformanceGoalView,
    PerformanceReviewView, PerformanceWorkActionView,
)

from .views import (
    CrmOpportunityViewSet,
    CrmSyncEventViewSet,
    CrmAutomationRunViewSet,
    CrmFollowUpViewSet,
    CrmPhoneIntakeView,
    CrmTaskViewSet,
    CrmWorkQueueView,
    CustomerActivityViewSet,
    CustomerTransactionViewSet,
    CustomerViewSet,
)

router = DefaultRouter()
router.register(r"customers", CustomerViewSet, basename="crm-customer")
router.register(r"transactions", CustomerTransactionViewSet, basename="crm-transaction")
router.register(r"activities", CustomerActivityViewSet, basename="crm-activity")
router.register(r"opportunities", CrmOpportunityViewSet, basename="crm-opportunity")
router.register(r"sync-events", CrmSyncEventViewSet, basename="crm-sync-event")
router.register(r"tasks", CrmTaskViewSet, basename="crm-task")
router.register(r"follow-ups", CrmFollowUpViewSet, basename="crm-follow-up")
router.register(r"automation-runs", CrmAutomationRunViewSet, basename="crm-automation-run")

app_name = "customers"
urlpatterns = [
    path("performance-calendar/", PerformanceCalendarView.as_view(), name="performance-calendar"),
    path("performance-calendar/goals/", PerformanceGoalView.as_view(), name="performance-goal"),
    path("performance-calendar/goals/<int:pk>/approve/", ApprovePerformanceRewardView.as_view(), name="performance-approve"),
    path("performance-calendar/review/", PerformanceReviewView.as_view(), name="performance-review"),
    path("performance-calendar/work/", PerformanceCalendarTaskView.as_view(), name="performance-create-work"),
    path("performance-calendar/work/<str:kind>/<int:pk>/complete/", PerformanceWorkActionView.as_view(), {"action": "complete"}, name="performance-complete"),
    path("performance-calendar/work/<str:kind>/<int:pk>/reschedule/", PerformanceWorkActionView.as_view(), {"action": "reschedule"}, name="performance-reschedule"),
    path("work-queue/", CrmWorkQueueView.as_view(), name="crm-work-queue"),
    path("phone-intake/", CrmPhoneIntakeView.as_view(), name="crm-phone-intake"),
    path("customers/<int:pk>/contact-cards/", CustomerContactCardView.as_view(), name="contact-cards"),
    path("contact-cards/telegram/", ContactCardTelegramWebhook.as_view(), name="contact-card-telegram"),
    *router.urls,
]
