from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from .models import Subject, Note, NoteFile
from .forms import NoteForm
from django.contrib.auth import login
from .forms import NoteForm, SubjectForm, UserRegistrationForm
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from django.core.cache import cache
from mai_schedule import get_lessons, lessons_for_week, filter_exams, _week_bounds, WEEKDAYS
from django.contrib import messages
from .models import Subject, Note, NoteFile, StudentProfile
from .forms import NoteForm, SubjectForm, UserRegistrationForm, ProfileGroupForm
from urllib.parse import quote
from django.http import HttpResponse


def home(request):
    # Если пользователь авторизован, показываем только ЕГО предметы
    if request.user.is_authenticated:
        subjects = Subject.objects.filter(author=request.user)
    else:
        subjects = []  # Неавторизованным показываем пустой список

    return render(request, 'core/home.html', {'subjects': subjects})


@login_required
def subject_detail(request, subject_id):
    subject = get_object_or_404(Subject, id=subject_id, author=request.user)
    notes = subject.notes.all()

    return render(request, 'core/subject_detail.html', {'subject': subject, 'notes': notes})


# НОВАЯ ФУНКЦИЯ: Декоратор пускает сюда только авторизованных
@login_required
def create_note(request, subject_id):  # <-- Добавили прием subject_id
    # Сразу находим предмет, в который пользователь хочет добавить заметку
    subject = get_object_or_404(Subject, id=subject_id)

    if request.method == 'POST':
        form = NoteForm(request.POST, request.FILES)
        if form.is_valid():
            note = form.save(commit=False)
            note.author = request.user
            note.group = request.user.profile.group
            # АВТОМАТИЧЕСКАЯ ПРИВЯЗКА ПРЕДМЕТА:
            note.subject = subject
            note.save()

            files = request.FILES.getlist('files')
            for f in files:
                NoteFile.objects.create(note=note, file=f)

            return redirect('subject_detail', subject_id=subject.id)
    else:
        form = NoteForm()

    # Передаем subject в шаблон, чтобы вывести его название в заголовке
    return render(request, 'core/create_note.html', {'form': form, 'subject': subject})


# Добавь эти функции в конец файла views.py

@login_required
def note_detail(request, note_id):
    note = get_object_or_404(Note, id=note_id, author=request.user)
    return render(request, 'core/note_detail.html', {'note': note})

@login_required
def delete_note(request, note_id):
    note = get_object_or_404(Note, id=note_id)
    # Запоминаем ID предмета, чтобы после удаления вернуть пользователя на страницу этого предмета
    subject_id = note.subject.id

    if request.method == 'POST':
        # Метод delete() у заметки автоматически вызовет и удаление привязанных файлов,
        # благодаря нашим сигналам в models.py!
        note.delete()
        return redirect('subject_detail', subject_id=subject_id)

    return redirect('subject_detail', subject_id=subject_id)


def register(request):
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Сразу авторизуем пользователя после успешной регистрации
            login(request, user)
            return redirect('home')
    else:
        form = UserRegistrationForm()
    return render(request, 'core/register.html', {'form': form})

@login_required
def create_subject(request):
    if request.method == 'POST':
        form = SubjectForm(request.POST)
        if form.is_valid():
            # Берем данные, но пока не сохраняем в базу
            subject = form.save(commit=False)
            # Привязываем предмет к тому, кто нажал кнопку
            subject.author = request.user
            subject.save() # Теперь сохраняем
            return redirect('home')
    else:
        form = SubjectForm()
    return render(request, 'core/create_subject.html', {'form': form})


@login_required
def delete_subject(request, subject_id):
    # Находим предмет, проверяя, что он принадлежит текущему пользователю
    subject = get_object_or_404(Subject, id=subject_id, author=request.user)

    if request.method == 'POST':
        # Удаляем предмет. Заметки и файлы удалятся автоматически каскадом!
        subject.delete()

    # Возвращаем на главную страницу в любом случае
    return redirect('home')


@login_required
def schedule_view(request):
    group_name = request.user.profile.group.name

    # Получаем смещение недели из URL (?week=1 или ?week=-1), по умолчанию 0
    try:
        week_offset = int(request.GET.get('week', 0))
    except ValueError:
        week_offset = 0

    target_day = date.today() + timedelta(weeks=week_offset)
    week_start, week_end = _week_bounds(target_day)

    error_message = None
    days_schedule = []

    # Проверяем кэш (ключ уникальный для каждой группы)
    cache_key = f"mai_schedule_{group_name}"
    all_lessons = cache.get(cache_key)

    if all_lessons is None:
        try:
            all_lessons = get_lessons(group_name)
            # Сохраняем в кэш на 1 час (3600 секунд)
            cache.set(cache_key, all_lessons, 3600)
        except HTTPError as e:
            if e.code == 404:
                error_message = f"Группа «{group_name}» не найдена на сервере МАИ. Проверьте точное название в админке."
            else:
                error_message = f"Сервер МАИ вернул ошибку {e.code}."
        except (URLError, OSError, ValueError) as e:
            error_message = f"Не удалось загрузить расписание: {e}"

    if all_lessons is not None:
        week_lessons = lessons_for_week(all_lessons, target_day)

        by_date = {}
        for lesson in week_lessons:
            by_date.setdefault(lesson.date, []).append(lesson)

        # Собираем дни с понедельника по субботу (воскресенье показываем, только если там вдруг есть пары)
        for offset in range(7):
            current_day = week_start + timedelta(days=offset)
            day_lessons = by_date.get(current_day, [])
            if day_lessons or current_day.weekday() < 6:
                days_schedule.append({
                    'date': current_day,
                    'weekday': WEEKDAYS[current_day.weekday()],
                    'lessons': day_lessons,
                    'is_today': current_day == date.today(),
                })

    context = {
        'group_name': group_name,
        'week_start': week_start,
        'week_end': week_end,
        'week_offset': week_offset,
        'prev_week': week_offset - 1,
        'next_week': week_offset + 1,
        'days_schedule': days_schedule,
        'error_message': error_message,
    }
    return render(request, 'core/schedule.html', context)



@login_required
def edit_note(request, note_id):
    note = get_object_or_404(Note, id=note_id, author=request.user)

    if request.method == 'POST':
        form = NoteForm(request.POST, instance=note)
        if form.is_valid():
            form.save()

            # Удаляем отмеченные галочками старые файлы (сигнал post_delete сотрет их с диска)
            delete_ids = request.POST.getlist('delete_files')
            if delete_ids:
                NoteFile.objects.filter(id__in=delete_ids, note=note).delete()

            # Дозагружаем новые файлы
            for f in request.FILES.getlist('files'):
                NoteFile.objects.create(note=note, file=f)

            messages.success(request, "Заметка успешно обновлена.")
            return redirect('note_detail', note_id=note.id)
    else:
        form = NoteForm(instance=note)

    return render(request, 'core/edit_note.html', {'form': form, 'note': note})


@login_required
def profile_view(request):
    profile, _ = StudentProfile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        form = ProfileGroupForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, f"Учебная группа изменена на {profile.group.name}.")
            return redirect('home')
    else:
        form = ProfileGroupForm(instance=profile)

    return render(request, 'core/profile.html', {'form': form})


@login_required
def import_subjects(request):
    if request.method != 'POST':
        return redirect('home')

    profile, _ = StudentProfile.objects.get_or_create(user=request.user)
    if not profile.group:
        messages.error(request, "Сначала выберите учебную группу в профиле.")
        return redirect('profile')

    group_name = profile.group.name
    cache_key = f"mai_schedule_{group_name}"
    all_lessons = cache.get(cache_key)

    if all_lessons is None:
        try:
            all_lessons = get_lessons(group_name)
            cache.set(cache_key, all_lessons, 3600)
        except (HTTPError, URLError, OSError, ValueError) as e:
            messages.error(request, f"Не удалось загрузить расписание для {group_name}: {e}")
            return redirect('home')

    # Собираем уникальные названия предметов из всего семестра (обрезаем до max_length=100)
    schedule_subjects = sorted({
        lesson.subject.strip()[:100]
        for lesson in all_lessons
        if lesson.subject and lesson.subject.strip()
    })

    # Проверяем, какие предметы уже заведены у этого студента, чтобы не плодить дубликаты
    existing_names = set(
        Subject.objects.filter(author=request.user).values_list('name', flat=True)
    )

    new_subjects = [
        Subject(author=request.user, name=name)
        for name in schedule_subjects
        if name not in existing_names
    ]

    if new_subjects:
        Subject.objects.bulk_create(new_subjects)
        messages.success(request, f"Импортировано новых предметов из расписания: {len(new_subjects)}.")
    else:
        messages.info(request, "Все предметы из расписания уже есть в вашем списке.")

    return redirect('home')

@login_required
def download_note_md(request, note_id):
    note = get_object_or_404(Note, id=note_id, author=request.user)

    md_text = f"# {note.title}\n\n{note.content}"
    response = HttpResponse(md_text, content_type="text/markdown; charset=utf-8")

    # Кодируем имя файла по RFC 5987, чтобы корректно работала кириллица
    filename = quote(f"{note.title}.md")
    response["Content-Disposition"] = f"attachment; filename*=UTF-8''{filename}"
    return response


@login_required
def exams_view(request):
    profile, _ = StudentProfile.objects.get_or_create(user=request.user)
    if not profile.group:
        return render(request, 'core/exams.html', {
            'group_name': None,
            'upcoming_exams': [],
            'past_exams': [],
            'error_message': "Сначала выберите учебную группу в профиле.",
        })

    group_name = profile.group.name
    error_message = None
    upcoming_exams = []
    past_exams = []

    cache_key = f"mai_schedule_{group_name}"
    all_lessons = cache.get(cache_key)

    if all_lessons is None:
        try:
            all_lessons = get_lessons(group_name)
            cache.set(cache_key, all_lessons, 3600)
        except HTTPError as e:
            if e.code == 404:
                error_message = f"Группа «{group_name}» не найдена на сервере МАИ."
            else:
                error_message = f"Сервер МАИ вернул ошибку {e.code}."
        except (URLError, OSError, ValueError) as e:
            error_message = f"Не удалось загрузить расписание экзаменов: {e}"

    if all_lessons is not None:
        today = date.today()
        for exam in filter_exams(all_lessons):
            days_left = (exam.date - today).days
            item = {
                'lesson': exam,
                'weekday': WEEKDAYS[exam.date.weekday()],
                'days_left': days_left,
            }
            if days_left >= 0:
                upcoming_exams.append(item)
            else:
                past_exams.append(item)

    return render(request, 'core/exams.html', {
        'group_name': group_name,
        'upcoming_exams': upcoming_exams,
        'past_exams': past_exams,
        'error_message': error_message,
    })