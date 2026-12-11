from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import *

router = DefaultRouter()
router.register('pods', PodViewSet)
router.register('employees', EmployeeViewSet)
router.register('brands', BrandViewSet)
router.register('processes', ProcessViewSet)
router.register('assignments', AssignmentViewSet)
router.register('rules', RuleViewSet)
router.register('holidays', HolidayViewSet)
router.register('unavailability', UnavailabilityViewSet)
router.register('rosters', RosterViewSet, basename='roster')
router.register('entries', RosterEntryViewSet)

urlpatterns = router.urls + [
    path('dashboard/', dashboard, name='dashboard'),
]
