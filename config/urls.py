from django.urls import path
from django.contrib.auth import views as auth
from hub import views
urlpatterns = [path('api/push/config/',views.push_config),path('api/push/subscribe/',views.push_subscribe),path('setup/',views.setup),path('',views.shell),path('login/',auth.LoginView.as_view()),path('logout/',auth.LogoutView.as_view()),path('api/session/',views.session),path('api/sync/',views.sync),path('api/history/<uuid:item_id>/',views.history),path('api/upload/',views.upload),path('api/files/<uuid:item_id>/',views.attachment),path('api/export/',views.export),path('sw.js',views.service_worker)]
