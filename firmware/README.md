# Файлы GSDeb 12

В [120003](120003) сохранены 47 файлов из корневой системы 2.0.8. Пути соответствуют расположению в Debian. [Манифест](files.json) фиксирует SHA-256, владельцев и права доступа из tar. Бинарные библиотеки, ядро и пакеты Debian в этом дереве отсутствуют. Исходники двух вспомогательных программ на C находятся в [native](native).

| Задача | Реализация |
| --- | --- |
| Запуск Debian и Xfce | [gs-direct-start](120003/usr/local/bin/gs-direct-start), [xfce-gs](120003/usr/local/bin/xfce-gs) |
| Панель, блокировка, мастер настройки | [gs-shell.py](120003/usr/local/bin/gs-shell.py), [gs-login.py](120003/usr/local/bin/gs-login.py), [gs-welcome](120003/usr/local/bin/gs-welcome) |
| Дисплей, звук, кнопки | [gs-display.py](120003/usr/local/bin/gs-display.py), [gs-pcm](120003/usr/local/bin/gs-pcm), [gs-keys.py](120003/usr/local/bin/gs-keys.py) |
| Обновления | [gsdeb-ota](120003/usr/local/bin/gsdeb-ota), [открытый ключ](120003/etc/gsdeb/ota.pub) |

[120004](120004) содержит восемь файлов подписанного OTA. Из них изменился `gs-shell.py`, остальные упакованы для совместимости с форматом обновления. Установка выполняется [штатным клиентом](../docs/OTA.md). Не копируйте это дерево поверх работающей ОС.

[Пакеты Debian](../PACKAGES.tsv) · [Ограничения распространения](../docs/DISTRIBUTION.md) · [Сборка](../docs/BUILD.md)
