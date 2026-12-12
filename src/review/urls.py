from django.urls import path

from . import views

app_name = "review"

urlpatterns = [
    path("entity/<int:entity_id>/", views.entity, name="entity"),
    path("entity/<int:entity_id>/comment/", views.comment_add, name="comment_add"),
    path("entity/<int:entity_id>/reviewed/", views.mark, name="mark"),
    path("entity/<int:entity_id>/in-review/", views.unmark, name="unmark"),
    path("comment/<int:comment_id>/reply/", views.reply_add, name="reply_add"),
    path("comment/<int:comment_id>/status/<str:status>/", views.comment_status, name="comment_status"),
    path("group/<int:group_id>/", views.group, name="group"),
    path("group/<int:group_id>/data-quality/", views.quality, name="quality"),
    path("group/<int:group_id>/approve/", views.approve, name="approve"),
    path("group/<int:group_id>/withdraw/", views.withdraw, name="withdraw"),
]
