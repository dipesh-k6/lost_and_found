from django.urls import path
from . import views

urlpatterns = [
    path('submitfound/', views.FoundItemView.as_view(), name= 'submit_found_page'),
    path('reportlost/', views.LostItemView.as_view(), name= 'report_lost_page'),
    path('suggest-category/', views.SuggestCategoryView.as_view(), name='suggest_category_page'),
    path(
        'category-suggestions/review/',
        views.ReviewCategorySuggestionsView.as_view(),
        name='review_category_suggestions_page',
    ),
    path(
        'category-suggestions/<int:suggestion_id>/action/',
        views.ActOnCategorySuggestionView.as_view(),
        name='act_category_suggestion',
    ),
    path('<int:item_id>/', views.ItemDetailView.as_view(), name='item_detail_page'),
    path('status/<int:item_id>/', views.UpdateItemStatusView.as_view(), name='update_item_status'),
    path('edit/<int:item_id>', views.EditItem.as_view(), name='edit_item_page'),
    path('delete/<int:item_id>', views.DeleteItem.as_view(), name='delete_item_page')
]