from django.contrib import admin
from .models import StudyGroup, StudentProfile, Subject, Note, NoteFile

# Делаем так, чтобы файлы можно было прикреплять прямо на странице создания заметки
class NoteFileInline(admin.TabularInline):
    model = NoteFile
    extra = 1

@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'group', 'author', 'created_at')
    list_filter = ('subject', 'group')
    search_fields = ('title', 'content')
    inlines = [NoteFileInline] # Подключаем файлы внутрь заметки

admin.site.register(StudyGroup)
admin.site.register(StudentProfile)
admin.site.register(Subject)