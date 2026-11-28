from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_delete
from django.dispatch import receiver
import os
from django.utils import timezone

class StudyGroup(models.Model):
    name = models.CharField(verbose_name="Номер группы", max_length=20, unique=True)
    def __str__(self): return self.name
    class Meta:
        verbose_name = "Учебная группа"
        verbose_name_plural = "Учебные группы"

class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    group = models.ForeignKey(StudyGroup, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Группа")
    def __str__(self): return self.user.username
    class Meta:
        verbose_name = "Профиль студента"
        verbose_name_plural = "Профили студентов"

class Subject(models.Model):
    author = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="Студент")
    name = models.CharField(verbose_name="Название предмета", max_length=100)
    def __str__(self): return self.name
    class Meta:
        verbose_name = "Предмет"
        verbose_name_plural = "Предметы"

class Note(models.Model):
    author = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name="Автор")
    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE, related_name="notes", verbose_name="Группа")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="notes", verbose_name="Предмет")
    title = models.CharField(verbose_name="Заголовок/Тема", max_length=200)
    content = models.TextField(verbose_name="Текст заметки (конспект/дз)", blank=True)
    created_at = models.DateTimeField(verbose_name="Время создания", auto_now_add=True)
    updated_at = models.DateTimeField(verbose_name="Время обновления", auto_now=True)

    def __str__(self): return f"{self.subject.name} - {self.title}"
    class Meta:
        verbose_name = "Заметка"
        verbose_name_plural = "Заметки"
        ordering = ['-created_at']

# Функция для динамического пути сохранения файлов
def user_directory_path(instance, filename):
    # Получаем текущее время
    now = timezone.now()
    username = instance.note.author.username
    # Подставляем реальный год и месяц через f-строку
    return f"notes_files/user_{username}/{now.year}/{now.strftime('%m')}/{filename}"

class NoteFile(models.Model):
    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name="files", verbose_name="Заметка")
    # Используем нашу функцию вместо жестко заданной строки
    file = models.FileField(upload_to=user_directory_path, verbose_name="Файл")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self): return self.file.name
    class Meta:
        verbose_name = "Файл к заметке"
        verbose_name_plural = "Файлы к заметкам"

# СИГНАЛ: Срабатывает всегда после удаления записи NoteFile из БД
@receiver(post_delete, sender=NoteFile)
def auto_delete_file_on_delete(sender, instance, **kwargs):
    if instance.file:
        if os.path.isfile(instance.file.path):
            os.remove(instance.file.path)