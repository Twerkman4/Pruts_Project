from django.urls import path

from . import views

app_name = "datarequests"

urlpatterns = [
    path("group/<int:group_id>/", views.overview, name="overview"),
    path("group/<int:group_id>/start/", views.start, name="start"),
    path("group/<int:group_id>/schedule/", views.schedule_save, name="schedule_save"),
    path("group/<int:group_id>/update/", views.update, name="update"),
    path("entity/<int:entity_id>/question/<int:rq_id>/", views.question, name="question"),
    path("entity/<int:entity_id>/question/<int:rq_id>/site/<int:site_id>/", views.question, name="question_site"),
    path("entity/<int:entity_id>/topic/<str:topic>/", views.topic_grid, name="topic"),
    path("entity/<int:entity_id>/responsibles/", views.responsibles_save, name="responsibles_save"),
    path("entity/<int:entity_id>/questions.xlsx", views.question_list, name="question_list"),
    path("entity/<int:entity_id>/sites/add/", views.site_add, name="site_add"),
    path("site/<int:site_id>/toggle/", views.site_toggle, name="site_toggle"),
    path("answer/<int:answer_id>/delete/", views.answer_delete, name="answer_delete"),
    path("answer/<int:answer_id>/evidence/", views.evidence_add, name="evidence_add"),
    path("evidence/<int:attachment_id>/delete/", views.evidence_delete, name="evidence_delete"),
    path("evidence/<int:attachment_id>/file/", views.evidence_file, name="evidence_file"),
    path("evidence/<int:attachment_id>/replace/", views.evidence_replace, name="evidence_replace"),
]
