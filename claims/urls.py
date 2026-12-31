from django.urls import path
from . import views

urlpatterns = [
    path("", views.ClaimsDashboardView.as_view(), name="claims_dashboard_page"),
    path("submit/<int:item_id>/", views.SubmitClaimView.as_view(), name="submit_claim_page"),
    path("<int:claim_id>/accept/", views.AcceptClaimView.as_view(), name="accept_claim"),
    path("<int:claim_id>/reject/", views.RejectClaimView.as_view(), name="reject_claim"),
    path("<int:claim_id>/close/", views.CloseClaimView.as_view(), name="close_claim"),
    path("<int:claim_id>/block/", views.BlockClaimantView.as_view(), name="block_claimant"),
    path(
        "unblock/<int:item_id>/<int:user_id>/",
        views.UnblockUserView.as_view(),
        name="unblock_user",
    ),
    path("<int:claim_id>/return/", views.ConfirmReturnView.as_view(), name="confirm_return"),
    path(
        "<int:claim_id>/reward/",
        views.RewardFinderPlaceholderView.as_view(),
        name="reward_finder_page",
    ),
]
