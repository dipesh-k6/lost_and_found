from django.urls import path
from . import views

urlpatterns = [
    path("", views.InboxView.as_view(), name="chat_inbox_page"),
    path("<int:conversation_id>/", views.ChatRoomView.as_view(), name="chat_room_page"),
    path(
        "<int:conversation_id>/messages/",
        views.PollMessagesView.as_view(),
        name="chat_poll_messages",
    ),
    path(
        "<int:conversation_id>/send/",
        views.SendMessageView.as_view(),
        name="chat_send_message",
    ),
]
