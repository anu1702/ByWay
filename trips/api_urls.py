from django.urls import path

from trips import api

urlpatterns = [
    path("login/", api.api_login, name="api_login"),
    path("register/", api.api_register, name="api_register"),
    path("me/", api.api_me, name="api_me"),
    path("contacts/", api.api_contacts, name="api_contacts"),
    path("contacts/<int:contact_id>/", api.api_contact_detail, name="api_contact_detail"),
    path("places/search/", api.api_place_search, name="api_place_search"),
    path("safe/search/", api.api_safe_search, name="api_safe_search"),
    path("sessions/", api.api_session_begin, name="api_session_begin"),
    path("sessions/<int:session_id>/", api.api_session, name="api_session"),
    path("sessions/<int:session_id>/location/", api.api_session_location, name="api_session_location"),
    path("sessions/<int:session_id>/answer/", api.api_session_answer, name="api_session_answer"),
    path("sessions/<int:session_id>/end/", api.api_session_end, name="api_session_end"),
    path("sessions/<int:session_id>/unsafe-end/", api.api_session_unsafe_end, name="api_session_unsafe_end"),
    path("group/", api.api_group, name="api_group"),
    path("trips/", api.api_trips, name="api_trips"),
    path("profile/", api.api_profile, name="api_profile"),
]
