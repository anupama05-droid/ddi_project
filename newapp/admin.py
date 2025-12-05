from django.contrib import admin
from .models import *
# Register your models here.

admin.site.register(reg)
admin.site.register(Doctor)
admin.site.register(Appointment)
admin.site.register(Transaction)
admin.site.register(FeedbackUser)
admin.site.register(FeedbackDoctor)

