"""Course routes.

`courses` keeps the name the sidebar already links to, so navigation needed no
change when this step replaced the placeholder view.

A course is addressed by its slug rather than a primary key or its raw code:
the code contains a space, and `%20` in every course URL is not what the house
pattern means by "the identifier staff read aloud". The slug is derived from
the code, so the two never disagree.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.CourseDirectoryView.as_view(), name="courses"),
    path("add/", views.CourseCreateView.as_view(), name="course_add"),
    path("<slug:slug>/", views.CourseDetailView.as_view(), name="course_detail"),
    path("<slug:slug>/edit/", views.CourseEditView.as_view(), name="course_edit"),
    path(
        "<slug:slug>/sessions/add/",
        views.CourseSessionAddView.as_view(),
        name="course_session_add",
    ),
    path(
        "<slug:slug>/enrolment/",
        views.CourseEnrolmentView.as_view(),
        name="course_enrolment",
    ),
    path(
        "<slug:slug>/deactivate/",
        views.CourseDeactivateView.as_view(),
        name="course_deactivate",
    ),
]
