from django.urls import path
from . import views

urlpatterns = [
    path("predict/", views.predict, name="predict"),
    path(
        "season-simulation/",
        views.season_simulation,
        name="season_simulation",
    ),
]