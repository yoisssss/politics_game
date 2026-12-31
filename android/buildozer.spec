[app]

# Название приложения (видно на телефоне и в списке приложений)
title = Кабинет министров

# Идентификатор пакета: org.yoisss.kabmin
package.name = kabmin
package.domain = org.yoisss

# Исходники лежат в android/src (там же копии чистых модулей из app/)
source.dir = src
source.include_exts = py,png,jpg,kv,atlas,ttf,json

# Версию синхронизирует packaging/prepare_android.py из app/__init__.py
version = 1.2.3

# Python 3 + Kivy 2.3.2; чистый Python, без tkinter
requirements = python3,kivy==2.3.2

# Адаптивная ориентация: интерфейс перестраивается под портрет и ландшафт
orientation = all
fullscreen = 0

# Иконка (если файл android/icon.png будет добавлен — Buildozer её подхватит)
# icon.filename = %(source.dir)s/data/icon.png

# Android SDK/NDK
android.api = 33
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True
# Собираем подписанный release-APK (подпись задаётся через P4A_RELEASE_* в CI)
android.release_artifact = apk

# python-for-android: в ветке master (v2026.05.09) установка чистых
# Python-зависимостей не передаёт pip платформенные теги Android, из-за чего
# колёса вроде charset_normalizer-*-android_24_arm64_v8a.whl отклоняются.
# В develop это исправлено; фиксируем проверенный коммит.
p4a.branch = develop
p4a.commit = 94e0dafad0c5e76a7f2ce4afd2630e41f3cb8ef9

[buildozer]
log_level = 2
warn_on_root = 1
