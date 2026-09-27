from django.contrib import admin
from .models import Announcement, Conversation, Message, Notification, NotificationTemplate, SchoolEvent
admin.site.register([Announcement, Conversation, Message, Notification, NotificationTemplate, SchoolEvent])
