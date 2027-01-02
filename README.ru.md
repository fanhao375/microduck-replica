# Реплика Microduck

**Русский** · [English](README.en.md) · [简体中文](README.md)

В [Studio 2027.1.2](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2027.1.2) для Radxa ZERO 3W можно выбрать [русский или английский язык](software/studio/docs/i18n.md) в настройках интерфейса. По умолчанию используется китайский.

Независимый проект по созданию полной реплики робота [Microduck от Pollen Robotics](https://pollen-robotics.com/microduck/). **Основная сборка на Feetech HD-1910 и Radxa ZERO 3W собрана, работает и проверена на реальном роботе.** Здесь собраны материалы по закупке компонентов, печати, сборке, калибровке, управлению и обучению. [Видео робота](#роботы-в-действии) · [Что уже готово](#состояние-проекта).

## Образ для вашей платы

Перед загрузкой сверьте полное название модели на плате. Для **Radxa ZERO 3W** и **Orange Pi Zero 3W (A733)** нужны разные образы SD-карт.

| Плата | Скачать образ | Первый запуск |
|---|---|---|
| **Radxa ZERO 3W** | [Образ ZERO 3W · 1104](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) · [Предыдущий стабильный образ](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261027) | [Прошивка и настройка ZERO 3W](software/image/烧录和第一次使用.md) |
| **Radxa Cubie A7Z** | [Релиз-кандидат A7Z RC1 от сообщества (.img.xz)](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz) · [SHA-256](https://github.com/qianruiluo/microduck-replica-a7z/releases/download/a7z-duck-image-20261212-rc1/a7z-duck-image-20261212-rc1.img.xz.sha256) | [Установка RC1 (на китайском)](radxa-cubie-a7z/image/README.md) · [Описание выпуска](https://github.com/qianruiluo/microduck-replica-a7z/releases/tag/a7z-duck-image-20261212-rc1) |
| **Orange Pi Zero 3W (Allwinner A733)** | [Предварительный образ Orange Pi R2](https://github.com/Liangjin5437/microduck-replica/releases/tag/orangepi-zero3w-20261112-r2) | [Исправление установки пароля до первого запуска](software/orangepi-zero3w/image/README.md) · Управляющая программа запускается в режиме только чтения. Загрузка с SD-карты на плате A733 ещё требует проверки. |
| **Плата SigmaStar** | Планируется перенос силами сообщества; опубликованного образа пока нет | [Ветка интеграции](https://github.com/fanhao375/microduck-replica/tree/community/sigmastar) · Точная модель платы и инструкции по прошивке и первому запуску пока не определены. |

**Только для Radxa ZERO 3W.** На новую карту запишите образ 1104 из таблицы. Он запускается со стабильной версией ПО, указанной на странице релиза. **Уже используемая карта:** откройте **Studio → Настройки → Обновление ПО**, чтобы проверить наличие обновления и установить его. Исходным картам 1104 перед первым обновлением по сети нужна однократная подготовка и перезагрузка. [Подготовка исходных карт — на китайском](https://github.com/fanhao375/microduck-replica/blob/microduck-software-v2026.11.20/software/updater/stock1104/README.md)

Если на старой карте не определяется версия или кнопка обновления неактивна, сначала проверьте [службу обновления](software/updater/stock1104/README.md). Обновление Studio сохраняет установленный драйвер. При необходимости обновите драйвер отдельно.

**Сборка на Feetech HD-1910 проверена на реальном роботе: вставание, ходьба, кувырок вперёд и подъём после него.** Основная сборка использует **15 сервоприводов Feetech HD-1910**. Проект предоставляет **готовый образ системы** и **веб-панель Microduck Studio** для настройки Wi-Fi, калибровки и управления из браузера телефона или компьютера.

**Полный сценарий первого запуска также проверен на оборудовании:** запись образа → подключение к точке доступа и настройка Wi-Fi → калибровка сервоприводов и IMU → подключение геймпада и проверка аварийной остановки → вставание и ходьба. [Записи о проверке на оборудовании](docs/update-history.en.md#latest)

**Схема подключения — интерактивная 3D-модель с пошаговой подсветкой:** [открыть](https://fanhao375.github.io/microduck-replica/wiring3d/). Аккумулятор → плата с разъёмами «банан» → HUB → ноги / голова / IMU, а также камера, ToF, динамик и все разъёмы HAT. Можно рассмотреть, куда подключается каждый провод.

**[Motion Plaza](https://fanhao375.github.io/microduck-replica/motion-plaza/)** содержит записи симуляций и инструкции по установке на китайском. 13 официальных эмоций поставляются с драйвером.

## Роботы в действии

**Демонстрации на реальном оборудовании:** стойка вниз головой, прыжки, кувырок вперёд с подъёмом и ходьба по столу. Видео стойки и прыжков добавлены 2026-12-07.

<table>
<tr>
<th align="center" width="280">Стойка вниз головой</th>
<th align="center" width="280">Прыжки</th>
<th align="center" width="280">Кувырок и подъём</th>
<th align="center" width="280">Ходьба по столу</th>
</tr>
<tr>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-12-07-handstand.mp4"><img src="assets/demos/2026-12-07-handstand.gif" alt="Утка на Feetech балансирует на голове с поднятыми ногами" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-12-07-jumping.mp4"><img src="assets/demos/2026-12-07-jumping.gif" alt="Утка на Feetech прыгает и приземляется на коврик" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-10-24-roll-and-rise.mp4"><img src="assets/demos/2026-10-24-roll-and-rise.gif" alt="Робот делает кувырок вперёд и снова встаёт" width="260"></a></td>
<td align="center" valign="middle" width="280"><a href="assets/demos/2026-10-24-walking.mp4"><img src="assets/demos/2026-10-24-walking.gif" alt="Утка на Feetech идёт по столу" width="260"></a></td>
</tr>
<tr>
<td align="center" nowrap><a href="assets/demos/2026-12-07-handstand.mp4">Полное видео — MP4, около 6 секунд</a></td>
<td align="center" nowrap><a href="assets/demos/2026-12-07-jumping.mp4">Полное видео — MP4, около 6 секунд</a></td>
<td align="center" nowrap><a href="assets/demos/2026-10-24-roll-and-rise.mp4">Полное видео — MP4, около 8 секунд</a></td>
<td align="center" nowrap><a href="assets/demos/2026-10-24-walking.mp4">Полное видео — MP4, около 6 секунд</a></td>
</tr>
</table>

Прокрутите таблицу по горизонтали, чтобы увидеть остальные движения. GIF-анимации не содержат звука; полное видео со звуком открывается по нажатию на анимацию или ссылку MP4.

**[Образ для вашей платы](#образ-для-вашей-платы)** · **[Руководство по первому запуску — PDF и веб-версия](docs/上手指南/README.md)** · **[CAD и файлы для печати (Feetech V3, 29 декабря)](https://github.com/fanhao375/microduck-replica-cad#下载)** · **[Видео по сборке](#-видео-по-сборке)** · **[Список компонентов BOM](BOM/README.md)** · **[Проекты электроники](hardware/README.md)**

---

### Поддерживаемые сборки

- **Feetech HD-1910 + Radxa Zero 3W:** используйте образ системы и веб-панель Studio из этого репозитория.
- Для **Feetech HD-1910 и Radxa Cubie A7Z** рекомендуем [релиз-кандидат RC1 от сообщества](https://github.com/qianruiluo/microduck-replica-a7z/releases/tag/a7z-duck-image-20261212-rc1). [PR #82](https://github.com/fanhao375/microduck-replica/pull/82) открыт. Независимая проверка образа RC1 ещё предстоит.
- **Orange Pi Zero 3W (A733):** [перенос силами сообщества](software/orangepi-zero3w/README.md) с настройкой Wi-Fi и Studio. Движение ещё требует проверки на оборудовании. [Исправление R2 до первого запуска](software/orangepi-zero3w/image/README.md#r2-新卡更新).
- **SigmaStar** пока имеет только ветку для совместной разработки. Образ не опубликован.
- **Dynamixel XL330:** доступны соответствующие CAD-модели и материалы по сборке; необходимо совместимое управляющее ПО.

[Файлы для печати и список покупок](#файлы-для-печати-и-список-покупок) · [Подробное сравнение сервоприводов](docs/actuator-selection.en.md)

---

## Сообщество

В группе WeChat участники обсуждают сборку, возникающие проблемы и закупку компонентов.

Ниже — код **группы реплик утки № 20**. WeChat отключает вступление по QR-коду, когда в группе становится 200 участников.

<div align="center">
  <img src="assets/wechat-group-20-20270101.png" alt="QR-код группы реплик утки № 20 в WeChat" width="280">
  <br>
  <sub><b>Группа реплик утки № 20 · QR-код действителен до 2027-01-08</b> — коды групп WeChat действуют 7 дней<br>
  Если срок истёк, создайте <a href="https://github.com/fanhao375/microduck-replica/issues">issue</a>, и автор разместит новый код</sub>
</div>

---

## 📺 Видео по сборке

**[Серия на Bilibili «MicroDuck 从零安装教程» — сборка с нуля](https://space.bilibili.com/312747174/lists/9279084?type=season)** записана **机械行者Robo**, автором CAD-моделей и списка компонентов для сборки. Серия начинается с перечня деталей; каждый выпуск посвящён отдельному узлу. Озвучка на китайском, но на видео подробно показаны действия при сборке. По состоянию на 2026-10-12 опубликованы 6 из 8 выпусков:

Рядом со списком выпусков указаны аккаунты автора: **Bilibili, Xiaohongshu (RED) и Douyin**. Чтобы открыть аккаунт, отсканируйте код или нажмите на изображение.

<table>
<thead>
<tr><th>Выпуск</th><th>Содержание</th><th nowrap>Длительность</th><th>Bilibili</th><th>Xiaohongshu</th><th>Douyin</th></tr>
</thead>
<tbody>
<tr>
<td nowrap><a href="https://www.bilibili.com/video/BV1RoHX68EFV/">1</a></td><td width="260"><a href="https://www.bilibili.com/video/BV1RoHX68EFV/">Список деталей и крепежа</a></td><td nowrap>1:32</td>
<td rowspan="6" align="center" valign="middle" width="210"><a href="https://space.bilibili.com/312747174"><img src="assets/social/bilibili-qr.jpg" alt="Bilibili: 机械行者Robo" width="200"></a><br><sub><b>机械行者Robo</b><br>UID 312747174</sub></td>
<td rowspan="6" align="center" valign="middle" width="210"><a href="https://www.xiaohongshu.com/user/profile/5ad950114eacab046016f038"><img src="assets/social/xiaohongshu-qr.jpg" alt="Xiaohongshu: 机械行者" width="200"></a><br><sub><b>机械行者</b><br>ID 270594280</sub></td>
<td rowspan="6" align="center" valign="middle" width="210"><a href="https://www.douyin.com/user/MS4wLjABAAAArLa_6yE3GE-AoRURoQnIHdbbI7yM-GHhzlgLZ-XbeYE"><img src="assets/social/douyin-qr.jpg" alt="Douyin: 机械行者Robo" width="200"></a><br><sub><b>机械行者Robo</b><br>ID 1852366168</sub></td>
</tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1Xppb6tECr/">2</a></td><td><a href="https://www.bilibili.com/video/BV1Xppb6tECr/">Голени</a></td><td nowrap>2:21</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1ycpb6yEwB/">3</a></td><td><a href="https://www.bilibili.com/video/BV1ycpb6yEwB/">Бёдра</a></td><td nowrap>5:13</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1Kwpg6wE9G/">4</a></td><td><a href="https://www.bilibili.com/video/BV1Kwpg6wE9G/">Корпус</a></td><td nowrap>2:29</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1EEpg6nEkD/">5</a></td><td><a href="https://www.bilibili.com/video/BV1EEpg6nEkD/">Шея</a></td><td nowrap>0:40</td></tr>
<tr><td nowrap><a href="https://www.bilibili.com/video/BV1aKpE6hEzj/">6</a></td><td><a href="https://www.bilibili.com/video/BV1aKpE6hEzj/">Голова</a></td><td nowrap>5:50</td></tr>
</tbody>
</table>

### Файлы для печати и список покупок

Выберите файлы для своей модели сервоприводов, затем подготовьте соответствующие покупные компоненты.

| Материал | Сервоприводы | Где найти |
|---|---|---|
| **Файлы для печати и CAD** | **Feetech HD-1910** | [Раздел Feetech](https://github.com/fanhao375/microduck-replica-cad#飞特-hd-1910-打印资料): проект печати, исходники CAD и описание обновлений |
| **Файлы для печати и CAD** | **Dynamixel XL330** | [Раздел XL330](https://github.com/fanhao375/microduck-replica-cad#dynamixel-xl330-打印资料): соответствующие исходники CAD и инструкции по печати |
| **Список компонентов для сборки** | **Feetech HD-1910** | **[Просмотреть](BOM/README.md)** · **[Скачать Excel](BOM/装配BOM-机械行者Robo-2026-11-02-带采购链接.xlsx)**　Список от 机械行者Robo обновлён 2026-12-28. 33 печатные и 23 покупные позиции. Нужны прямой кабель и восемь подшипников для роликов. |

Сопрягаемые детали двух версий сервоприводов не взаимозаменяемы. Версии файлов и даты обновлений указаны в соответствующих разделах CAD. Этот список покупок предназначен для сборки на Feetech; сервоприводы XL330 и связанную электронику нужно проверять отдельно.

**Подключение компонентов:** **[интерактивная 3D-схема](https://fanhao375.github.io/microduck-replica/wiring3d/)** открывается также по нажатию на изображение ниже. Вращайте и масштабируйте модель, просматривайте каждый провод по шагам: аккумулятор → плата с разъёмами «банан» → HUB → ноги / голова / IMU, камера, ToF, динамик и разъёмы HAT.

Адрес схемы: <https://fanhao375.github.io/microduck-replica/wiring3d/>

<div align="center">
  <a href="https://fanhao375.github.io/microduck-replica/wiring3d/"><img src="docs/wiring3d/preview.png" alt="3D-схема подключения Microduck" width="420"></a>
</div>

---

## Состояние проекта

**Состояние на 2027-01-01: полная реплика на Feetech HD-1910 и Radxa ZERO 3W собрана и работает; первый запуск и управление движением проверены на реальном оборудовании.** [Видеозаписи](#роботы-в-действии) показывают ходьбу, кувырок с подъёмом, стойку вниз головой и прыжки. Вечером 2026-10-21 третий, только что собранный робот прошёл весь путь: запись образа, настройка Wi-Fi, калибровка, подключение геймпада, проверка аварийной остановки, вставание и ходьба. См. [запись о проверке](docs/update-history.en.md#latest).

**Выпущено для Radxa ZERO 3W**　В [Studio 2027.1.2](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2027.1.2) на странице движений видны загруженные модели. В [образ 1104](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) входят эта версия Studio, control.69 и [четыре модели v12](software/image/refresh1104/policies-v12/README.md) для посадки и вставания, катания на роликах, приседания и подъёма на роликах по команде.

**Если у вас уже есть карта 1104**　Сделайте резервную копию карты, выберите обычную ходьбу и отключите момент на сервоприводах. Подтвердите обновление, даже если установлена версия 2027.1.1. С драйвером control.69 Studio сохранит копию и обновит все четыре модели, только если они соответствуют заводскому комплекту. Пользовательские модели, обычная ходьба, калибровка и назначения кнопок сохранятся. Дождитесь сообщения о завершении на странице движений и перезагрузите робота. [Обновление и восстановление на китайском языке](software/studio/V12_UPDATE.md). Офлайн-проверки пройдены. Первый запуск, обновление, восстановление после сбоя и движения ещё предстоит проверить на роботе.

**Готовые материалы реплики:** документация по механике и подключению, список компонентов, образ системы, Studio и управление геймпадом. Источники и лицензии используемого управляющего ПО и моделей перечислены в [NOTICE](NOTICE.md). Собственные обученные модели, переносы на другие платы и дополнительные функции имеют отдельные границы проверки; их разработка продолжается.

[История обновлений](docs/update-history.en.md) и [ранние исследовательские заметки](PROGRESS.md) отражают проблемы и незавершённые работы на соответствующие даты. Объём проверки конкретного выпуска ПО, образа или ревизии платы смотрите в его записи.

---

## 🎓 Изучаем воплощённый ИИ с Microduck

Начните с [записей симуляции](https://fanhao375.github.io/microduck-replica/motion-plaza/) или [короткого обучения](software/training-studio/README.md). Пять итераций позволяют проверить обучение и экспорт. Для оценки походки нужна отдельная проверка на роботе.

В [атласе воплощённого ИИ](https://github.com/fanhao375/embodied-ai-atlas) собраны материалы на китайском, статьи и ссылки на код. Сравните PPO с [эвристическим обучением Джияи Вэна](https://trinkle23897.github.io/beating-neural-nets/#zh), где результаты симуляции помогают улучшать код контроллера.

---

## 💻 ПО: образ системы и Microduck Studio

<!-- По одной строке для текущего ПО и образа диска. Полные описания релизов хранить в истории, начиная с новых. -->

| Публикация / обновление | Radxa ZERO 3W | Когда использовать |
|---|---|---|
| 2027-01-02 | [Studio 2027.1.2](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-software-v2027.1.2) | На установленной карте 1104 откройте «Настройки → Обновление ПО». На совместимых картах [обновятся четыре заводские модели](software/studio/V12_UPDATE.md). Их можно восстановить на странице движений. |
| 2027-01-02 | [Образ 1104](https://github.com/fanhao375/microduck-replica/releases/tag/microduck-replica-image-20261104) | Для новой карты. Установлены Studio 2027.1.2, control.69 и четыре модели v12. В имени файла остаётся 20261104. Сверьте SHA-256 перед [записью](software/image/烧录和第一次使用.md). |

**Перед обновлением проверьте кнопки.** При совместимом драйвере, отключённом моменте и остановленной политике Studio может установить встряхивание, приседание, прыжок и стойку на голове. Установка не запускает движения. L3 и кнопка «влево» могут включать прыжок и стойку на голове соответственно. [Восстановление движений](software/studio/studio/bundled-actions/README.md) · [Подсветка J6](software/studio/deploy/j6/README.md) · [Исходный код драйвера](https://github.com/fanhao375/microduck/blob/534ae3c60e5c99e555118f84c4f90ec71ff108f5/docs/replica-builds.md)

<details>
<summary>Предыдущие выпуски ПО</summary>

- **2026-10-31** · [Исправление схемы: рот — ID 34, поворот головы — ID 32](docs/软件修订-20261031-r1.md) · [Переназначение геймпада, масштабирование камеры и SSH](docs/功能软件升级-20261030.md) — на китайском
- **2026-10-30** · [Диагностика IMU без подключённых сервоприводов](docs/仅接IMU的独立诊断与软件更新-20261030.md) — на китайском

[Полная история обновлений, загрузки и результаты проверок](docs/update-history.en.md#software-and-image-releases)

</details>

<p align="center"><a href="software/studio/README.md"><img src="assets/studio-overview-20261025-demo.jpg" alt="Интерфейс Microduck Studio с имитацией показаний устройства" width="920"></a><br><sub>Октябрь 2026 г. · Демонстрация интерфейса Studio с имитацией показаний устройства</sub></p>

**[Образ для вашей платы](#образ-для-вашей-платы)** · **[Первый запуск](docs/上手指南/README.md)** · **[Документация Studio](software/studio/README.md)**

Образ бесплатен для личных некоммерческих сборок; лицензии компонентов указаны в описании релиза. По умолчанию камера использует тестовый источник. Границы проверки физической камеры и ToF указаны в примечаниях к релизу.

---

## 🕺 Библиотека движений — Motion Plaza

[Motion Plaza](https://fanhao375.github.io/microduck-replica/motion-plaza/) содержит записи симуляций, источники, лицензии и доступные пакеты. В Studio входят встряхивание, приседание, прыжок и стойка на голове. Все 13 официальных эмоций устанавливаются с драйвером и не требуют импорта модели.

<p align="center"><a href="https://fanhao375.github.io/microduck-replica/motion-plaza/"><img src="assets/motion-plaza-20261125.webp" alt="Библиотека движений Microduck: главная страница и полный список движений" width="920"></a><br><sub>Поочерёдно показаны главная страница и полный список движений; нажмите, чтобы открыть библиотеку</sub></p>

Импортируйте загруженный пакет на роботе через **Studio → Движения** — требуется ПО 2026.11.25 или новее. Запустите движение один раз или нажмите на изображение клавиши, чтобы назначить его на кнопку геймпада. Можно предложить и собственные обученные движения; порядок описан в разделе отправки работ на сайте библиотеки.

**[Открыть библиотеку](https://fanhao375.github.io/microduck-replica/motion-plaza/)** · [Все движения](https://fanhao375.github.io/microduck-replica/motion-plaza/#all) · [Импорт движений в Studio — на китайском](https://github.com/fanhao375/microduck-replica/blob/microduck-software-v2026.11.25/software/studio/MODEL_IMPORT.md)

---

## 🔧 Механика: печать и сборка

**机械行者Robo ведёт отдельные материалы для Feetech HD-1910 и Dynamixel XL330.** Модели, проекты печати и описание обновлений находятся в CAD-репозитории. Выбирайте файлы под свои сервоприводы.

| Что нужно | Где найти |
|---|---|
| **Feetech HD-1910 · V3 · 2026-12-29** | [Скачать 3MF](https://raw.githubusercontent.com/fanhao375/microduck-replica-cad/f65e7b2afc2983e4d4d4025a8f6bc3b41f2e2ed0/%E6%89%93%E5%8D%B0/microduck-%E9%A3%9E%E7%89%B9%E7%89%88-%20%E6%9C%BA%E6%A2%B0%E8%A1%8C%E8%80%85%20%E6%8B%93%E7%AB%B9%E6%91%86%E7%9B%98V3%E7%89%88%E6%9C%AC%20%E5%A2%9E%E5%8A%A0%E8%A1%A5%E5%85%89%E7%81%AF%E8%84%B8%E6%9D%BF%E6%A8%A1%E5%9E%8B%20BambuStudio2026-12-29.3mf) · [Раскладка](https://github.com/fanhao375/microduck-replica-cad#打印). На шестом столе размещены лицевая панель с подсветкой и крепление объектива, на четвёртом — корпус с вырезом под выключатель HUB. [SolidWorks и STEP — v2.2](https://github.com/fanhao375/microduck-replica-cad/releases/tag/v2.2). |
| **Ролики для Feetech HD-1910 · 2026-11-19** | 机械行者Robo обновил проект печати. Напечатайте два одинаковых кронштейна, по одному для каждой стороны. На столе № 6 размещены четыре цельные шины из TPU. [Скачать 3MF для Bambu Studio](https://raw.githubusercontent.com/fanhao375/microduck-replica-cad/2dd453f467af0469afb10a042f3cc02accc59bf3/%E6%89%93%E5%8D%B0/microduck-%E9%A3%9E%E7%89%B9%E7%89%88-BambuStudio2026-11-19.3mf) · [Проект Feetech на MakerWorld](https://makerworld.com.cn/zh/models/2963569-microduck#profileId-3478428) |
| **Модели и материалы для печати** | **[Раздел Feetech HD-1910](https://github.com/fanhao375/microduck-replica-cad#飞特-hd-1910-打印资料)** · **[Раздел XL330](https://github.com/fanhao375/microduck-replica-cad#dynamixel-xl330-打印资料)** |
| **Инструкции по сборке** | **[Руководство в PDF](https://github.com/fanhao375/microduck-replica-cad/blob/master/安装说明书/microduck装配安装说明书.pdf)** · **[Видеоуроки](#-видео-по-сборке)**. Используйте детали, соответствующие выбранной сборке. |
| **Список покупок** | **[Просмотреть BOM](BOM/README.md)** · **[Скачать Excel](BOM/装配BOM-机械行者Robo-2026-11-02-带采购链接.xlsx)**　Список для Feetech от 2026-12-28. Ориентировочная сумма — 2 711,75 юаня. Сервоприводы и электронику для XL330 проверяйте отдельно. |

[Релизы CAD-репозитория](https://github.com/fanhao375/microduck-replica-cad/releases) · [Журнал сборки](BUILD-LOG.en.md)

---

## 🔌 Электроника: пять плат

В репозитории есть проекты платы IMU для общей шины, разветвителя шины сервоприводов и платы контактов аккумулятора. Главная плата — **Radxa ZERO 3W**, работающая с открытой платой расширения **RPI Robot HAT** от Pollen Robotics.

<table>
<tr>
<th>Плата IMU для общей шины</th>
<th>Разветвитель шины сервоприводов</th>
<th>Плата контактов аккумулятора</th>
<th>Главная плата<br>Radxa ZERO 3W</th>
<th>Официальная плата расширения<br>RPI Robot HAT</th>
</tr>
<tr>
<td align="center" valign="middle" width="170"><a href="assets/hw/imu-to-dxl-1v0a-3d.png"><img src="assets/hw/imu-to-dxl-1v0a-3d.png" alt="3D-модель платы IMU для общей шины" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/wire-hub-1v0a-3d.png"><img src="assets/hw/wire-hub-1v0a-3d.png" alt="3D-модель разветвителя шины сервоприводов" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/pogo-pin-1v0a-3d.png"><img src="assets/hw/pogo-pin-1v0a-3d.png" alt="3D-модель платы контактов аккумулятора" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/radxa-zero3w-official.webp"><img src="assets/hw/radxa-zero3w-official.webp" alt="Официальное изображение платы Radxa ZERO 3W" width="160"></a></td>
<td align="center" valign="middle" width="170"><a href="assets/hw/rpi-robot-hat-official.png"><img src="assets/hw/rpi-robot-hat-official.png" alt="Официальная визуализация платы RPI Robot HAT от Pollen Robotics" width="160"></a></td>
</tr>
<tr>
<td align="center" valign="top"><a href="assets/hw/imu-to-dxl-1v0a-pcb.png">Вид печатной платы</a><br><a href="hardware/新版/imu_to_dxl_1V0A/">Файлы проекта</a></td>
<td align="center" valign="top"><a href="assets/hw/wire-hub-1v0a-pcb.png">Вид печатной платы</a><br><a href="hardware/新版/wire_hub_1V0A/">Файлы проекта</a></td>
<td align="center" valign="top"><a href="assets/hw/pogo-pin-1v0a-pcb.png">Вид печатной платы</a><br><a href="hardware/新版/POGO_PIN_1V0A/">Файлы проекта</a></td>
<td align="center" valign="top"><a href="https://item.taobao.com/item.htm?id=763812025816">Купить на Taobao</a><br><a href="https://docs.radxa.com/en/zero/zero3">Документация</a> · <a href="https://docs.radxa.com/en/zero/zero3/download#hardware-design">Конструкторские файлы</a></td>
<td align="center" valign="top"><a href="https://github.com/pollen-robotics/elec_RPI_Robot_HAT">Исходники KiCad</a><br><a href="https://github.com/pollen-robotics/elec_RPI_Robot_HAT/tree/main/production">Файлы для производства</a></td>
</tr>
</table>

Первые три изображения — визуализации разработанных плат; изображения Radxa и HAT взяты из официальных источников. Нажмите на изображение, чтобы открыть его в полном размере; см. [сведения об источниках](assets/hw/official-board-images.md). Radxa публикует схемы, чертежи с размерами и 3D-модели. Файлы EasyEDA Pro, модели STEP и сведения о проверке собственных плат находятся в соответствующих проектах.

[Все проекты электроники](hardware/README.md) · [Описание трёх плат](hardware/新版/README.md) · [Прошивка IMU для общей шины](hardware/imu_to_dxl/README.md)

---

## 🧠 Моделирование приводов: официальный BAM от Feetech

[**Официальный HD-1910 BAM от Feetech**](https://gitee.com/ftservo/ftservo-bam) содержит модели приводов и идентифицированные параметры для обучения в симуляции. В репозитории есть открытый [проект обучения](software/training/README.md) и [веб-панель обучения](software/training-studio/README.md). Конфигурация моделей и источники используемых здесь параметров описаны в [примечаниях к параметрам](docs/HD-1910-M6参数来源.md).

---

## 🖥️ Открытая среда обучения — Microduck Training Studio

**Microduck Training Studio** позволяет создавать эксперименты по обучению на компьютере, просматривать графики, приостанавливать и возобновлять обучение, оценивать контрольные точки и экспортировать модели ONNX через браузер. Она работает отдельно от Studio на роботе.

<p align="center"><a href="software/training-studio/README.md"><img src="assets/training-studio-20261025-demo.jpg" alt="Интерфейс Microduck Training Studio: 3D-модель, управление обучением и искусственные демонстрационные метрики" width="920"></a><br><sub>Среда обучения в демонстрационном режиме: 3D-вид показывает модель, графики построены по искусственным данным</sub></p>

Проверены короткий запуск обучения на реальном GPU, создание видео оценки и экспорт модели. Длительное обучение и проверка собственных обученных моделей на реальном роботе ещё предстоят.

**[Среда обучения и инструкция](software/training-studio/README.md)** · **[Руководство Action Lab](software/training-studio/web/custom-actions.md)** · **[Движок обучения](software/training/README.md)** · [Результаты проверки](software/training-studio/docs/verification.md)

---

## 🧰 Инструменты: прошивка, отладка и справочные материалы

В [каталоге инструментов](tools/README.en.md) утилиты сгруппированы по задачам.

| Задача | Инструменты и ссылки |
|---|---|
| Записать образ | **[Переносимая версия Rufus — EXE](tools/rufus/rufus-4.15p.exe)** · [Инструкция по прошивке](tools/rufus/README.md) |
| Отладить последовательное соединение и сервоприводы | **[Feetech FD и утилиты для последовательного порта](tools/飞特/README.md)** · [3D-веб-панель сервоприводов](tools/servo-web/README.md) |
| Найти документацию Feetech или SDK | **[Официальные руководства, характеристики моделей и SDK](docs/飞特资料/README.md)** с проверкой официальных версий и отдельными датами локальных копий |
| Проверить сервоприводы и разобраться с движением | [Тестер HD1910M](tools/FeeTech_HD1910M_Servo/README.md) · [Тестер STS3215](tools/sts3215Servo_testtool/README.md) · [Анализ походки](tools/gait-analysis/README.md) |

---

## 🦆 Вклад участников сообщества

Этот репозиторий — работа многих людей. Здесь отмечены принятый код и результаты проверок на стенде.

| Участник | Вклад |
|---|---|
| [@yoyojacky](https://github.com/yoyojacky) | **Инструмент на Rust для проверки сервоприводов Feetech** — [PR #27](https://github.com/fanhao375/microduck-replica/pull/27), принят. Собственная минимальная реализация протокола STS/SCS: формирование кадров, контрольные суммы, ping, чтение и запись регистров, разбор состояния. CLI сканирует шину с отображением прогресса, считывает состояние, перемещает привод в заданное положение, выполняет одиночные и групповые тесты с отчётом об ошибке положения, пиковом токе, нагрузке и температуре, а также результатом PASS/FAIL. Стендовая проверка одной командой с итоговой таблицей: [`tools/sts3215Servo_testtool/`](tools/sts3215Servo_testtool/). |
| [@Abo1ish](https://github.com/Abo1ish) | **Прошивка платы IMU и отображение положения в отладочной панели** — [PR #32](https://github.com/fanhao375/microduck-replica/pull/32), принят. Основа прошивки STM32G031 для платы imu_to_dxl, исходники которой официальный проект не публиковал. Проверена на оборудовании; есть тесты на компьютере и [`VALIDATION.md`](hardware/imu_to_dxl/firmware/VALIDATION.md) с чётким описанием границ проверки: [`hardware/imu_to_dxl/firmware/`](hardware/imu_to_dxl/firmware/). Показания IMU передаются через J-Link в веб-панель, где корпус 3D-утки повторяет положение реальной платы. Флаг `--imu-jlink` включает работу с платой, `--imu-demo` — демонстрацию без неё: [`tools/servo-web/`](tools/servo-web/). |
| [@yansis2026](https://github.com/yansis2026) | **Мобильная панель и офлайн-управление голосом** — [PR #52](https://github.com/fanhao375/microduck-replica/pull/52), принят. Панель `/m` предоставляет геймпад, управление моделями и изображение камеры. Телефон отправляет звук микрофона по HTTPS на робота, где его распознаёт Vosk; это работает без интернета при подключении к точке доступа утки. Автор проверил сценарий на своём роботе. Принятая версия прошла программные регрессионные проверки; повторная проверка на оборудовании ещё предстоит. См. [руководство по телефону и офлайн-работе](software/studio/deploy/OFFLINE.md). |
| [@Liangjin5437](https://github.com/Liangjin5437) | **Перенос на две платы.** Для Cubie A7Z добавлены первоначальная настройка, UART и групповые обращения к шине, поддержка Feetech HD-1910 и IMU, Studio, управление температурой и инструменты сборки образа — [#54](https://github.com/fanhao375/microduck-replica/pull/54). Затем добавлен [просмотр камеры IMX219 в формате 4:3](radxa-cubie-a7z/control/camera/README.md), проверенный автором на своей утке A7Z — [#58](https://github.com/fanhao375/microduck-replica/pull/58). Перенос на [Orange Pi Zero 3W — A733](software/orangepi-zero3w/README.md) добавляет настройку через точку доступа, установку пароля Studio и управляющую программу в режиме только чтения — [#55](https://github.com/fanhao375/microduck-replica/pull/55). |
| [@wwwgrass](https://github.com/wwwgrass) | **Голос, калибровка и обслуживание в Studio.** Добавлены [озвучивание ответов через Doubao и прослушивание в браузере — #61](https://github.com/fanhao375/microduck-replica/pull/61), [мобильный чат с ИИ, движения головы и рта, ввод с камеры — #62](https://github.com/fanhao375/microduck-replica/pull/62), [проверка установки IMU и сохранение ориентации в позе HOME — #63](https://github.com/fanhao375/microduck-replica/pull/63) с совместимым драйвером. Также добавлены [резервное копирование и восстановление настроек, безопасное выключение и загрузка сертификата для телефона — #64](https://github.com/fanhao375/microduck-replica/pull/64). Дополнительное [исправление экспозиции IMX219 при слабом освещении — #65](https://github.com/fanhao375/microduck-replica/pull/65) успешно скомпилировано; качество изображения ещё требует проверки на оборудовании. |
| Участник группы WeChat | **Способ загрузки Radxa Zero 3W V1.12J.** В этой партии Wi-Fi заменён на AIC8800DS2, поэтому одной замены загрузчика на вариант Radxa недостаточно. Опытным путём установлено, что дерево устройств тоже нужно взять у Radxa. Рабочая комбинация: **загрузчик B1 + DTB B1 + ядро Armbian 6.1.115 + пользовательская среда Trixie**. Результат записан в [журнале проблем](踩坑记录.md#软件) и [инструкции к образу](tools/radxa/镜像使用说明.md) — оба документа на китайском. |

---

## Проекты сообщества

Участники развивают и собственные проекты, связанные с уткой:

| Проект | Автор | Описание |
|---|---|---|
| [microduck-color-studio](https://github.com/LathamZ/microduck-color-studio) — [демонстрация](https://lathamz.github.io/microduck-color-studio/) | [@LathamZ](https://github.com/LathamZ) | **3D-студия окраски утки: подберите цвета в браузере до печати.** Можно раскрасить каждую из 70 деталей, выбрать материал — PLA, матовый, PETG, металлик, TPU или с углеродным наполнителем — и освещение. Укажите имеющиеся пластики, чтобы получить рекомендации по палитре: использовать имеющиеся, добавить один цвет или нанести акриловые акценты. Можно импортировать свой 3MF, например версию Feetech, и экспортировать **цветной 3MF с несколькими столами** и STL отдельных деталей. Есть профили Bambu P1S / A1 mini / H2D, китайский и английский интерфейсы, поддержка телефона. |
| [MICDUCK_FTHD1901_REBUILD](https://github.com/fengj4780-sudo/MICDUCK_FTHD1901_REBUILD) | [@fengj4780-sudo](https://github.com/fengj4780-sudo) | **Доработка конструкции Feetech с дополнительным усилением деталями, изготовленными на ЧПУ.** Основана на наших [редактируемых моделях SolidWorks](https://github.com/fanhao375/microduck-replica-cad). Конструкция адаптирована к Feetech — автор называет привод HD1901, в файлах деталей указан HD-1910-C001; усилены слабые места, устранены пересечения при сборке и исправлены повреждённые модели. **Пять деталей ног можно заменить изготовленными на ЧПУ** для лучшего распределения нагрузки. Прототипирование продолжается; оценка автора — около 45 юаней за все пять деталей с доставкой. Печатный вариант тоже возможен и прочнее исходного. Есть готовый 3MF для Bambu H2D, сопла 0,4 мм и пяти столов, а также изменённые исходники SolidWorks — на китайском. |
| [MicroDuck-Fan](https://github.com/redelephant2025/MicroDuck-Fan) | [@redelephant2025](https://github.com/redelephant2025) | **Верхняя крышка головы с креплением для вентилятора.** Два варианта под осевой вентилятор 1504 или турбину 2006 с боковым выдувом. Есть STL-файлы крышки и прижимных планок, размеры винтов и схемы установки. Автор проверил обе модели в слайсере. Примерка и проверка охлаждения ещё впереди. При сборке проверьте зазор между верхними углами обеих плат и крышкой. |
| [Microduck-kissqy](https://github.com/kissqy/Microduck-kissqy) | [@kissqy](https://github.com/kissqy) | **Материалы по обучению и управлению роботом на Feetech HD1910.** Включают панель обучения, настройку окружения, управление заданиями, экспорт ONNX, панель управления роботом, прошивки и демонстрационные видео. В разделе алгоритмов проект рекомендован как практический пример организации обучения. |
| [Microduck-HL](https://github.com/DesertsP/microduck_hl) | [@DesertsP](https://github.com/DesertsP) | **Контроллер ходьбы HD-1910 на C.** Работает без нейросети. При разработке часть коэффициентов рассчитали по примерам обученной модели. [Происхождение параметров](https://github.com/DesertsP/microduck_hl/blob/main/docs/POLICY_PROVENANCE.md). |

Сделали инструмент, инструкцию, модификацию или обученную модель для утки? Создайте issue со ссылкой, чтобы добавить проект в список.

Хотите поучаствовать — создайте [issue](https://github.com/fanhao375/microduck-replica/issues) или отправьте PR. Полезны электроника, прошивки, алгоритмы, документация и измерения. **Особенно ценны измерения:** правило репозитория — честно фиксировать результаты, как положительные, так и отрицательные.

---

## Документация

Пути указаны относительно корня репозитория. CAD-модели механики хранятся отдельно. Документы по ссылкам преимущественно на китайском или английском.

| Раздел | Расположение | Описание и ссылки |
|---|---|---|
| Первый запуск и сборка | [CAD-репозиторий](https://github.com/fanhao375/microduck-replica-cad) · [BOM/](BOM/README.md) | [Первый запуск](docs/上手指南/README.md) · [Список покупок](BOM/README.md) · [Видео по сборке](#-видео-по-сборке) |
| ПО и образ | [software/](software/README.md) | [Studio](software/studio/README.md) · [Сборка образа](software/image/README.md) |
| Среда и проект обучения | [software/training-studio/](software/training-studio/README.md)<br>[software/training/](software/training/README.md) | Веб-панель, среда симуляции и экспорт моделей |
| Электроника и прошивки | [hardware/](hardware/README.md) | [Проекты плат](hardware/README.md) · [Прошивка IMU](hardware/imu_to_dxl/README.md) |
| Инструменты отладки и анализа | [tools/](tools/README.en.md) | [Каталог инструментов](tools/README.en.md) · Прошивка, последовательный порт, материалы Feetech и анализ |
| Документация и записи | [docs/](docs/README.en.md) | [Вся документация](docs/README.en.md) · [Проблемы и решения](踩坑记录.md) · [Журнал отладки](调试记录.md) · [Журнал сборки](BUILD-LOG.en.md) |
| История и сообщество | [docs/](docs/README.en.md#research-and-archives) | [Отслеживание обновлений исходного проекта — на китайском](docs/官方更新跟踪.md) · [История обновлений](docs/update-history.en.md) · [Вклад сообщества](docs/community-contributions.en.md) |

---

## Лицензии и источники

У кода, материалов симуляции и включённых моделей разные лицензии. См. [лицензии и указание авторства](NOTICE.md) и [условия использования моделей](software/image/overlay/usr/share/doc/microduck/模型说明.txt). **Образ реплики предназначен для личных некоммерческих сборок; распространять его в составе платных продуктов запрещено.**

Это независимый проект, не связанный с Pollen Robotics и не одобренный этой компанией.

### ❤️ Поддержать автора

Проект развивается благодаря сборке, отладке, разработке ПО и подготовке документации. Если материалы и инструменты оказались полезны, поставьте Star ⭐, сообщите об ошибке или расскажите о своей сборке. Можно также добровольно поддержать автора небольшой суммой на кофе и дальнейшее сопровождение. Спасибо всем, кто помогает проекту.

<p align="center"><a href="assets/wechat-support.jpg"><img src="assets/wechat-support.jpg" alt="QR-код для добровольной поддержки через WeChat; нажмите, чтобы открыть исходное изображение" width="240"></a><br><sub>Добровольная поддержка через WeChat · Нажмите на изображение, чтобы открыть его в полном размере</sub></p>
