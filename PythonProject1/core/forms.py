from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Note, Subject, StudyGroup, StudentProfile

class NoteForm(forms.ModelForm):
    class Meta:
        model = Note
        fields = ['title', 'content']

# Форма для добавления предмета
class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ['name']

# Расширенная форма регистрации
class UserRegistrationForm(UserCreationForm):
    # Добавляем выпадающий список со всеми группами из базы
    group = forms.ModelChoiceField(queryset=StudyGroup.objects.all(), label="Ваша учебная группа", required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = UserCreationForm.Meta.fields # Оставляем стандартные поля (username, пароли)

    # Переопределяем метод сохранения, чтобы создать StudentProfile
    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            user.save()
            # Автоматически создаем профиль и привязываем выбранную группу
            StudentProfile.objects.create(user=user, group=self.cleaned_data['group'])
        return user



class ProfileGroupForm(forms.ModelForm):
    group = forms.ModelChoiceField(
        queryset=StudyGroup.objects.all(),
        label="Ваша учебная группа",
        required=True,
    )

    class Meta:
        model = StudentProfile
        fields = ['group']