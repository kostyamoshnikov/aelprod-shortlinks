// Only matches fixed interface strings. Values in form controls never enter the catalogue.
(() => {
  'use strict';
  const words = Object.assign(Object.create(null), {
  "Выпустить короткую ссылку": "Create a short link",
  "К реестру ↓": "Link directory ↓",
  "Выйти": "Sign out",
  "Для каждого поста, афиши и рассылки создавайте отдельный код.": "Use a separate code for each post, poster and newsletter.",
  "Публичный адрес назначения": "Public destination URL",
  "Тип ссылки": "Link type",
  "Кампания": "Campaign",
  "Одержимость": "Whiplash",
  "Канал": "Channel",
  "Размещение": "Placement",
  "Пост о старте продаж": "Ticket launch post",
  "Короткий код": "Short code",
  "(необязательно)": "(optional)",
  "Добавить UTM-метки": "Add UTM tags",
  "Выпустить": "Create",
  "Реестр ссылок": "Link directory",
  "Найдено ссылок": "Links found",
  "Статистика в CREW": "Statistics in CREW",
  "Поиск в реестре": "Search links",
  "Код, кампания или размещение": "Code, campaign or placement",
  "Статус": "Status",
  "Найти": "Search",
  "Сбросить": "Reset",
  "Короткая ссылка": "Short link",
  "Кампания и размещение": "Campaign and placement",
  "Действия": "Actions",
  "Статистика ссылок": "Link statistics",
  "Мои ссылки и CREW": "My links and CREW",
  "Переходы за $days дн.": "Clicks over $days days",
  "· Найдено ссылок": "· Links found",
  "Поиск": "Search",
  "Период": "Period",
  "Показать": "Show",
  "Код": "Code",
  "Переходы": "Clicks",
  "Аэлита Продакшен. Короткие ссылки": "AELITA PRODUCTION. Short links",
  "АЭЛИТА": "AELITA",
  "ПРОДАКШЕН": "PRODUCTION",
  "Навигация": "Navigation",
  "Сократить": "Shorten",
  "UTM-метки": "UTM tags",
  "Мои ссылки": "My links",
  "Основной сайт": "Main website",
  "Кабинет команды": "Team dashboard",
  "Обработка данных": "Data processing",
  "Сообщить о ссылке": "Report a link",
  "Мои ссылки · АЭЛИТА ПРОДАКШЕН": "My links · AELITA PRODUCTION",
  "На устройстве": "On this device",
  "Короткие": "Short",
  "ссылки": "links",
  "Адрес страницы": "Page URL",
  "https://… или код aelprod.ru": "https://… or aelprod.ru code",
  "Вставить ссылку": "Paste link",
  "Название": "Title",
  "по желанию": "optional",
  "Например, афиша на декабрь": "For example, December events",
  "ВКонтакте": "VK",
  "Почта": "Email",
  "Печать": "Print",
  "Источник": "Source",
  "Тип трафика": "Medium",
  "Вариант объявления и ключевое слово": "Ad variation and keyword",
  "Вариант": "Variation",
  "Ключевое слово": "Keyword",
  "Копировать с метками": "Copy tagged link",
  "Адрес будет публичным. Не добавляйте пароли и личные данные.": "This URL will be public. Keep passwords and personal data out of it.",
  "Последние": "Recent",
  "Все ссылки →": "All links →",
  "Название, адрес или UTM": "Title, address or UTM",
  "Искать по названию, адресу или UTM": "Search by title, address or UTM tag",
  "Избранное": "Favourites",
  "Мой кабинет": "My account",
  "Изменить": "Edit",
  "Включить синхронизацию": "Enable sync",
  "Войти по личному ключу": "Sign in with a personal key",
  "Мой личный ключ": "My personal key",
  "Сохранить резервную копию": "Save backup",
  "Восстановить из файла": "Restore from file",
  "Для сотрудников": "For staff",
  "Подключите рабочий кабинет через CREW.": "Connect your work account through CREW.",
  "Связать с CREW": "Connect to CREW",
  "Открыть CREW в Telegram": "Open CREW in Telegram",
  "Мои отчёты в CREW": "My reports in CREW",
  "Админка «Аэлиты»": "AELITA admin panel",
  "Данные и выход": "Data and sign-out",
  "Из коллекции удаляются только записи. Выпущенные короткие ссылки продолжат работать.": "Removing entries from your collection leaves the short links active.",
  "Очистить этот кабинет на устройстве": "Clear this account on this device",
  "Удалить серверную копию": "Delete server copy",
  "АЭЛИТА ПРОДАКШЕН ·": "AELITA PRODUCTION ·",
  "Разделы": "Sections",
  "Создать": "Create",
  "Кабинет": "Account",
  "Закрыть": "Close",
  "Куда ведёт": "Destination",
  "Короткие ссылки": "Short links",
  "Аэлиты": "by AELITA",
  "Вставьте адрес страницы, короткую ссылку или её код.": "Paste a page URL, short link or code.",
  "Ссылка или код": "Link or code",
  "Вставить": "Paste",
  "Очистить": "Clear",
  "Проверить": "Check",
  "Статистика переходов": "Click statistics",
  "переходов за $days дней": "clicks over $days days",
  "К отчётам": "Reports",
  "Проверить ссылку": "Check link",
  "Вход в кабинет": "Account sign-in",
  "Работать со ссылками без входа": "Use links without signing in",
  "Логин": "Username",
  "Пароль": "Password",
  "Войти": "Sign in",
  "Статистика и данные": "Statistics and data",
  "Сервис коротких ссылок ООО «АЭЛИТА ПРОДАКШЕН» (ИНН 4000027320) позволяет сократить публичный адрес без входа. Команда также выпускает ссылки для отдельных постов, рассылок и афиш.": "The short link service operated by AELITA PRODUCTION LLC (Russian tax ID 4000027320) lets you shorten a public URL without signing in. The team also creates links for individual posts, newsletters and posters.",
  "Метки и короткие ссылки": "Tags and short links",
  "Генератор собирает адрес с UTM-метками в браузере. При сокращении сервис получает и сохраняет адрес вместе с метками. Адрес можно увидеть при проверке ссылки. Не добавляйте пароли, данные покупателей и личные коды доступа.": "The generator builds a URL with UTM tags in your browser. When you shorten it, the service receives and stores the URL and its tags. Anyone checking the link can see the URL. Keep passwords, customer data and personal access codes out of your links.",
  "Личный кабинет «Мои ссылки»": "My links account",
  "Кабинет сохраняет названия, короткие и исходные ссылки, время добавления и избранное на вашем устройстве. На общем устройстве после работы очистите локальную копию. Ссылки остаются публичными для тех, кому известен код.": "Your device stores titles, short links, original URLs, the time each entry was added and your favourites. On a shared device, clear the local copy when you finish. Anyone who knows a code can still open the link.",
  "Синхронизация включается по вашему выбору. Устройство шифрует коллекцию перед отправкой. Сервер хранит зашифрованную копию, производный идентификатор, версию и технические даты. Сервис сокращения отдельно обрабатывает исходный адрес, чтобы перенаправлять посетителей. Не добавляйте личные данные в ссылки и названия.": "Sync is optional. Your device encrypts your collection before sending it. The server stores an encrypted copy, a derived identifier, a version and technical timestamps. The shortener processes the original URL separately to redirect visitors. Keep personal data out of links and titles.",
  "Личный ключ открывает кабинет на других устройствах. Храните его отдельно от резервной копии. Восстановить потерянный ключ через поддержку нельзя. Удалить копию с сервера можно в кабинете. Также она удаляется после 365 дней без синхронизации. Удаление из коллекции не отключает публичный адрес и не меняет статистику.": "Your personal key opens your account on other devices. Store it separately from your backup. Support cannot recover a lost key. You can delete the server copy from your account. It is also deleted after 365 days without syncing. Removing a link from your collection leaves the public address and statistics unchanged.",
  "Если сотрудник связывает кабинет с CREW по одноразовому коду, сервис сохраняет связь с его одобренной учётной записью и последний выбранный им код ссылки. Можно убрать черновик или отвязать кабинет. Связь удаляется при отзыве доступа или удалении облачного кабинета. Она не предоставляет дополнительных прав на отчёты и управление ссылками.": "If a staff member connects an account to CREW with a one-time code, the service stores the connection to their approved account and their most recently selected link code. They can remove the draft or disconnect the account. The connection is deleted when access is revoked or the cloud account is deleted. Connecting grants no additional reporting or link management rights.",
  "Что считает сервис": "What we count",
  "При переходе сервис увеличивает суточный счётчик соответствующей ссылки. В отчёте команда видит дату по московскому времени, код, число переходов и подпись размещения, заданную при создании ссылки. Итоги хранятся до 365 дней. Один человек может перейти по одной ссылке несколько раз.": "Each visit increments that link’s daily counter. The team’s report shows the date in Moscow time, the code, the click count and the placement label set when the link was created. Totals are retained for up to 365 days. One person may visit the same link multiple times.",
  "Статистика доступна владельцу и одобренным им пользователям Telegram. Разрешение на просмотр может быть ограничено одной кампанией. Выгрузка CSV требует отдельного разрешения.": "The owner and Telegram users approved by the owner can view statistics. Access can be limited to a single campaign. CSV export requires separate permission.",
  "Вход в отчёты": "Signing in to reports",
  "Для управления доступом CREW передаёт имя, имя пользователя при наличии и числовой идентификатор Telegram. Сайт проверяет подпись Telegram при входе и хранит разрешения отдельно от счётчиков. Заявки действуют семь дней. Отзыв доступа удаляет запись сотрудника и завершает его сеансы. Для входа используется технический cookie на четыре часа.": "To manage access, CREW sends the person’s name, username if available and numerical Telegram ID. The website verifies the Telegram signature at sign-in and stores permissions separately from counters. Requests remain valid for seven days. Revoking access deletes the staff record and ends their sessions. Sign-in uses a technical cookie that lasts four hours.",
  "Какие данные использует приложение": "Data the app uses",
  "При обработке запроса приложение проверяет признаки автоматического предпросмотра и известных роботов. Оно не сохраняет в отчёте IP-адрес, заголовок браузера, адрес страницы-источника или идентификатор зрителя. На страницах aelprod.ru отсутствуют рекламные пиксели и аналитические cookies.": "When processing a request, the app checks for automated previews and known bots. Reports do not store IP addresses, browser headers, referring URLs or visitor IDs. Pages on aelprod.ru use no advertising pixels or analytics cookies.",
  "После перехода действуют правила обработки данных сайта назначения.": "After you follow a link, the destination website’s data policy applies.",
  "Политика основного сайта Аэлиты": "AELITA website privacy policy",
  "Связаться с оператором": "Contact the operator",
  "Вопросы о данных и коротких ссылках можно направить на": "Send questions about data and short links to",
  "Короткий адрес": "Short URL",
  "Скопировать": "Copy",
  "Поделиться": "Share",
  "QR-код": "QR code",
  "Сохранить в мои ссылки →": "Save to my links →",
  "QR-код размещения": "Placement QR code",
  "QR-код короткой ссылки": "Short link QR code",
  "Скачать PNG": "Download PNG",
  "Новая ссылка": "New link",
  "Копировать": "Copy",
  "Управление доступом": "Manage access",
  "Перед одобрением сверьте Telegram ID с сотрудником. Заявки действуют семь дней.": "Check the Telegram ID with the staff member before approval. Requests are valid for seven days.",
  "Доступ к кампании распространяется на все ссылки с этим названием, включая будущие. Отзыв завершает все сеансы сотрудника.": "Campaign access covers every link with this campaign name, including future links. Revoking access ends all the staff member’s sessions.",
  "Закрытая статистика": "Private statistics",
  "Открыть CREW": "Open CREW",
  "В личном чате отправьте /stats и нажмите «Открыть статистику».": "Send /stats in a private chat and select “Open statistics”.",
  "Какие ссылки показывать": "Links to show",
  "Выберите кампанию или все ссылки": "Choose a campaign or all links",
  "Разрешить выгрузку CSV": "Allow CSV export",
  "Шаблоны каналов": "Channel presets",
  "Рассылка": "Newsletter",
  "Афиша": "Poster",
  "Партнёр": "Partner",
  "Пробелы заменятся на подчёркивания. Существующие метки можно изменить.": "Spaces become underscores. You can edit existing tags.",
  "Генератор": "UTM tag",
  "UTM-меток": "generator",
  "Соберите отдельную ссылку для каждого канала и сравните переходы.": "Create a separate link for each channel and compare clicks.",
  "Для сборки меток включите JavaScript.": "Enable JavaScript to build UTM tags.",
  "Сократить готовую ссылку": "Shorten the tagged link",
  "Подставить сайт Аэлиты": "Use the AELITA website",
  "Ссылка с метками": "Tagged link",
  "Сократить →": "Shorten →",
  "Вставляйте только публичный адрес. Метки увидит каждый, у кого есть ссылка.": "Use a public URL only. Anyone with the link can see the tags.",
  "· Свой код и размещения": "· Custom codes and placements",
  "Ссылка скопирована.": "Link copied.",
  "Уже выпущенные ссылки": "Existing links",
  "· Отключена": "· Disabled",
  "Внешняя ссылка": "External link",
  "Ссылка Аэлиты": "AELITA link",
  "Для этого адреса пока нет коротких ссылок.": "No short links exist for this URL yet.",
  "Скопировано": "Copied",
  "Не удалось выполнить действие на телефоне.": "Couldn’t complete this action on your phone.",
  "Операция отменена.": "Action cancelled.",
  "Дождитесь завершения операции.": "Wait for the current action to finish.",
  "Отмена": "Cancel",
  "Выделите текст и скопируйте вручную.": "Select the text and copy it manually.",
  "Проверьте личный ключ целиком, включая регистр букв.": "Check the entire personal key, including upper and lower case.",
  "Неподдерживаемый формат коллекции.": "Unsupported collection format.",
  "Некорректная запись в коллекции.": "Invalid collection entry.",
  "Неверный адрес.": "Invalid URL.",
  "Ключ не подходит или копия повреждена. Текущие ссылки сохранены.": "The key is incorrect or the backup is damaged. Your current links are safe.",
  "Кабинет изменился в другой вкладке. Обновите страницу.": "This account changed in another tab. Refresh the page.",
  "Не удалось сохранить запись. Проверьте свободное место и доступ к хранилищу.": "Couldn’t save the entry. Check available space and storage permissions.",
  "Нет доступа к хранилищу. Перезапустите приложение или разрешите сохранение данных.": "Storage unavailable. Restart the app or allow data storage.",
  "Сервис недоступен. Проверьте интернет и повторите.": "Service unavailable. Check your connection and try again.",
  "Синхронизация пока недоступна. Локальная коллекция работает.": "Sync is unavailable. You can still use the local collection.",
  "Нет подтверждения от сервера.": "No confirmation from the server.",
  "Проверьте код CREW или запросите новый.": "Check the CREW code or request a new one.",
  "Кабинет не найден. Проверьте личный ключ.": "Account not found. Check your personal key.",
  "Откройте кабинет на aelprod.ru.": "Open your account on aelprod.ru.",
  "На другом устройстве есть изменения.": "There are changes on another device.",
  "Ключ уже используется. Войдите по нему.": "This key is in use. Sign in with it.",
  "Кабинет уже связан. Сначала отмените прежнюю связь в CREW.": "This account is already connected. Disconnect the previous account in CREW first.",
  "Для передачи нужна активная связь с CREW.": "An active CREW connection is required to send a link.",
  "Ссылка отключена или не найдена.": "Link disabled or not found.",
  "Много регистраций. Попробуйте позже.": "Too many registrations. Try again later.",
  "Недостаточно места на сервере. Сохраните копию.": "Insufficient server space. Save a backup.",
  "Сервер занят. Попробуйте позже.": "Server busy. Try again later.",
  "Действие не подтверждено сервером.": "The server hasn’t confirmed this action.",
  "Коллекция велика для синхронизации. Сохраните копию и освободите место.": "The collection is too large to sync. Save a backup and free some space.",
  "Сервер не подтвердил версию. Попробуйте ещё раз.": "The server hasn’t confirmed this version. Try again.",
  "Некорректная версия данных.": "Invalid data version.",
  "Есть изменения на другом устройстве. Откройте «Кабинет».": "Changes found on another device. Open Account.",
  "Сохранено на устройстве. Синхронизация отложена.": "Saved on this device. Sync postponed.",
  "Сохраните копию и освободите место в коллекции.": "Save a backup and free up space in the collection.",
  "Вместе больше 300 ссылок. Сохраните копию и освободите место.": "The combined collection exceeds 300 links. Save a backup and free up space.",
  "Это ключ входа. Сохраните его в менеджере паролей. Любой, кто получит ключ, сможет открыть коллекцию. Восстановить ключ через поддержку нельзя.": "This is your sign-in key. Save it in a password manager. Anyone with it can open your collection. Support cannot recover this key.",
  "Копировать ключ": "Copy key",
  "Включая синхронизацию, вы отправляете зашифрованную коллекцию на aelprod.ru. Копия хранится до удаления или 365 дней без синхронизации.": "Enabling sync sends your encrypted collection to aelprod.ru. The server keeps it until you delete it or go 365 days without syncing.",
  "Ключ сохранён · включить": "Key saved · enable",
  "Кабинет не подтверждён сервером.": "The server hasn’t confirmed your account.",
  "Синхронизация включена": "Sync enabled",
  "Готово": "Done",
  "Личный ключ": "Personal key",
  "Не удалось открыть кабинет.": "Couldn’t open the account.",
  "Слишком много данных для объединения.": "Too much data to merge.",
  "Найдено ссылок:": "Links found",
  ". Открытие заменит текущую локальную копию. Сохраните её заранее. При объединении у совпадающих ссылок сохранятся названия из нового кабинета.": ". Opening this account will replace your local copy. Save a backup first. When merging duplicate links, titles from the new account take priority.",
  "Объединить коллекции": "Merge collections",
  "Заменить локальную копию": "Replace local copy",
  "Коллекция обновлена": "Collection updated",
  "Две версии": "Two versions",
  "Текущая версия хранится на этом устройстве. Сохраните копию перед загрузкой версии с сервера. При объединении вернутся удалённые на одном из устройств записи.": "This device holds your current version. Save a backup before downloading the server version. Merging restores entries deleted on just one device.",
  "Сохранить копию": "Save a backup",
  "Сравнить и выбрать": "Compare and choose",
  "Нет копии на сервере": "No server copy",
  "Продолжить локально с новым ключом? Ссылки на устройстве сохранятся.": "Continue locally with a new key? Links on this device will be kept.",
  "Оставить на устройстве": "Keep on device",
  "Для восстановления нужен личный ключ": "You need your personal key to restore a backup",
  "Выберите резервную копию «АЭЛИТА · Ссылки».": "Choose an AELITA Links backup.",
  "Открыть копию": "Open backup",
  "Введите личный ключ, с которым был сохранён файл.": "Enter the personal key used when this file was saved.",
  "Открыть": "Open",
  "Добавить ссылки": "Add links",
  "В копии": "The backup contains",
  "ссылок. Совпадающие записи сохранят текущие названия. Ключ текущего кабинета не изменится.": "links. Matching entries will keep their current titles. Your current account key will stay the same.",
  "Добавить": "Add",
  "Копия добавлена": "Backup added",
  "Отвязать CREW": "Disconnect CREW",
  "Связь с рабочим кабинетом и переданный черновик будут удалены.": "This will remove the connection to your work account and the shared draft.",
  "Отвязать": "Disconnect",
  "Подключение CREW": "Connecting CREW",
  "Сначала включите синхронизацию. Затем вернитесь в раздел «Для сотрудников» и введите одноразовый код из CREW.": "Enable sync first. Then return to For staff and enter your one-time code from CREW.",
  "Связь с CREW": "CREW connection",
  "В боте @aelita_crew_bot откройте /stats → «Открыть статистику» → «Мои ссылки и CREW». Получите код и введите его в течение 10 минут. Никому не передавайте личный ключ.": "In @aelita_crew_bot, open /stats → Open statistics → My links and CREW. Get a code and enter it within 10 minutes. Keep your personal key private.",
  "Связать": "Connect",
  "Связь не подтверждена.": "Connection unconfirmed.",
  "Кабинет связан с CREW": "Account connected to CREW",
  "Проверить и сохранить": "Check and save",
  "Очистить адрес": "Clear URL",
  "Заменить черновик": "Replace draft",
  "В форме уже есть адрес. Открыть переданную ссылку вместо него?": "The form already contains a URL. Open the shared link instead?",
  "Заменить": "Replace",
  "Адрес отклонён. Проверьте ссылку и параметры.": "URL rejected. Check the link and its parameters.",
  "Нет доступа к выпуску ссылки.": "You don’t have permission to create this link.",
  "Такого кода нет.": "No such code.",
  "Переход по этой ссылке отключён.": "This link is disabled.",
  "Слишком много запросов. Повторите через минуту.": "Too many requests. Try again in a minute.",
  "Сервис временно недоступен. Повторите позже.": "Service temporarily unavailable. Try again later.",
  "Не удалось подтвердить домен.": "Couldn’t verify the domain.",
  "Код не подтверждён сервером.": "The server hasn’t confirmed the code.",
  "Сервис не подтвердил адрес.": "The service hasn’t confirmed the URL.",
  "Короткий адрес не подтверждён.": "Short URL unconfirmed.",
  "Проверьте длину адреса.": "Check the URL length.",
  "Для UTM-меток укажите исходный адрес.": "Enter the original URL to add UTM tags.",
  "Проверяем…": "Checking…",
  "В кабинете 300 ссылок. Удалите лишние записи.": "Your account holds 300 links. Remove some entries.",
  "Ссылка готова": "Link ready",
  "Уже в коллекции": "Already in your collection",
  "Ссылка добавлена": "Link added",
  "QR-код для": "QR code for",
  "Сохранить PNG": "Save PNG",
  "К ссылке": "Back to link",
  "История не сохранена.": "Couldn’t save history.",
  "Проверить назначение": "Check destination",
  "Убрать из избранного": "Remove from favourites",
  "В избранное": "Add to favourites",
  "Переименовать": "Rename",
  "Видно только в вашей коллекции.": "Visible only in your collection.",
  "Сохранить": "Save",
  "Передать в CREW": "Send to CREW",
  "заменит предыдущий черновик в вашем рабочем кабинете. Личное название не передаётся.": "will replace the previous draft in your work account. Your personal title stays private.",
  "Передать": "Send",
  "Черновик не подтверждён.": "Draft unconfirmed.",
  "Черновик передан": "Draft sent",
  "Откройте /stats в CREW и выберите «Мои ссылки и CREW». Для выпуска от команды потребуется рабочий вход.": "Open /stats in CREW and select My links and CREW. Sign in with your work account to create a team link.",
  "Убрать из коллекции": "Remove from collection",
  "Убрать ссылку": "Remove link",
  "Сам адрес останется доступен по коду. Удалится только запись из вашей коллекции.": "The URL will still work with its code. Only the entry in your collection will be deleted.",
  "Убрать": "Remove",
  "Убрано из коллекции": "Removed from collection",
  "Ссылок ·": "Links ·",
  "/ В избранном ·": "/ Favourites ·",
  "На другом устройстве есть изменения. Выберите версию.": "Another device has changes. Choose a version.",
  "Есть локальные изменения. Синхронизируйте перед выходом.": "Local changes are pending. Sync before signing out.",
  "Нет соединения. Показана последняя сохранённая копия.": "Offline. Showing the last saved copy.",
  "Синхронизация включена. Для входа с другого устройства нужен личный ключ.": "Sync enabled. You’ll need your personal key to sign in on another device.",
  "Пока только на этом устройстве. Включите синхронизацию, чтобы открыть ссылки на другом телефоне или компьютере.": "Only on this device for now. Enable sync to open your links on another phone or computer.",
  "Выбрать версию": "Choose version",
  "Синхронизировать": "Sync",
  "Выйти на этом устройстве": "Sign out on this device",
  "Очистить кабинет на устройстве": "Clear account on this device",
  "Связь с CREW подтверждена. Передать одну ссылку можно из её карточки.": "Connected to CREW. Send one link from its card.",
  "Вход по одобрению через /stats. Для связи с CREW включите синхронизацию и получите одноразовый код в рабочих отчётах.": "Access requires approval through /stats. To connect, enable sync and get a one-time code in work reports.",
  "Найдено ·": "Found ·",
  "Здесь появятся созданные и сохранённые ссылки.": "Links you create or save will appear here.",
  "Попробуйте другое название, адрес или метку.": "Try a different title, address or tag.",
  "Отметьте ссылку звёздочкой, чтобы быстро её найти.": "Star a link to find it quickly.",
  "Создайте первую ссылку или вставьте готовый код aelprod.ru.": "Create your first link or paste an existing aelprod.ru code.",
  "Мои": "My",
  "Личный": "Personal",
  "кабинет": "account",
  "Завершите текущее действие и повторите передачу.": "Finish the current action and try sending again.",
  "Нажмите и удерживайте поле адреса, затем выберите «Вставить».": "Press and hold the URL field, then select Paste.",
  "Имя в кабинете": "Account name",
  "Можно указать псевдоним или оставить поле пустым.": "Use a nickname or leave the field blank.",
  "Используйте до 42 символов.": "Use up to 42 characters.",
  "Вход по ключу": "Sign in with a key",
  "Введите личный ключ с другого устройства. Код сотрудника для этого не подходит.": "Enter your personal key from the other device. A staff code will not work here.",
  "Открыть кабинет": "Open account",
  "Файл слишком большой.": "File too large.",
  "Удалить локальную копию?": "Delete the local copy?",
  "Есть несинхронизированные изменения.": "Some changes haven’t synced.",
  "Сохраните файл и личный ключ. Несохранённые данные на этом устройстве будут потеряны. Облачная копия сохранится, если она была создана.": "Save the file and your personal key. Unsaved data on this device will be lost. Any existing cloud backup will be kept.",
  "Очистить и выйти": "Clear and sign out",
  "Удалить с сервера?": "Delete from server?",
  "Облачная копия и привязка CREW удалятся. На этом устройстве ссылки сохранятся с новым личным ключом.": "The cloud copy and CREW connection will be deleted. Your links will stay on this device with a new personal key.",
  "Удалить с сервера": "Delete from server",
  "Удаление не подтверждено.": "Deletion unconfirmed.",
  "Облачная копия удалена.": "Cloud copy deleted.",
  "Кабинет обновлён в другой вкладке": "Account updated in another tab",
  "Адрес выделен. Скопируйте его.": "URL selected. Copy it.",
  "Скопируйте ссылку, чтобы отправить её.": "Copy the link to share it.",
  "Вставьте адрес страницы или короткую ссылку Аэлиты.": "Paste a page URL or an AELITA short link.",
  "Скопируйте ссылку и нажмите «Вставить».": "Copy the link and select Paste.",
  "Откройте меню поля и выберите «Вставить».": "Open the field menu and select Paste.",
  "Проверяем доступ…": "Checking access…",
  "Вставьте адрес страницы.": "Paste a page URL.",
  "Проверьте адрес страницы.": "Check the URL.",
  "Укажите публичный адрес без логина и пароля.": "Enter a public URL without a username or password.",
  "Вставьте исходный адрес страницы до сокращения.": "Paste the original URL before shortening.",
  "Для Аэлиты нужен HTTPS-адрес без фрагмента после #.": "For AELITA, enter an HTTPS URL with no fragment after #.",
  "Проверьте параметры страницы Аэлиты.": "Check the AELITA page parameters.",
  "Укажите публичную страницу Аэлиты.": "Enter a public AELITA page.",
  "Заполните источник, тип трафика и кампанию.": "Enter the source, medium and campaign.",
  "Проверьте": "Check",
  ". Допустимы буквы, цифры, дефис, точка и подчёркивание, до 120 знаков.": ". Use up to 120 letters, digits, hyphens, dots or underscores.",
  "Ссылка с метками длиннее 1600 знаков. Сократите адрес или метки.": "The tagged link exceeds 1,600 characters. Shorten the URL or tags.",
  "Здесь появится готовый адрес": "Your URL will appear here",
  "Ссылка с метками скопирована.": "Tagged link copied.",
  "Адрес выделен. Выберите «Копировать».": "URL selected. Choose Copy.",
  "Афиша / печатный QR": "Poster / printed QR",
  "Сайт": "Website",
  "Другое": "Other",
  "Укажи полный публичный адрес с http:// или https://.": "Enter a full public URL starting with http:// or https://.",
  "Проверь формат адреса назначения.": "Check the destination URL format.",
  "Укажи публичный HTTP- или HTTPS-адрес без логина и пароля.": "Enter a public HTTP or HTTPS URL without a username or password.",
  "Проверь доменное имя адреса назначения.": "Check the destination domain name.",
  "Укажи адрес с публичным доменным именем.": "Enter a URL with a public domain name.",
  "Вставь исходный адрес вместо уже сокращённой ссылки Аэлиты.": "Paste the original URL instead of an existing AELITA short link.",
  "Укажи публичный IP-адрес назначения.": "Enter a public destination IP address.",
  "Проверь формат IPv6-адреса назначения.": "Check the destination IPv6 address format.",
  "Для сайта Аэлиты укажи HTTPS-адрес публичной страницы без фрагмента.": "Use a public HTTPS page on the AELITA website without a URL fragment.",
  "Укажи адрес публичной страницы события или материала.": "Enter the URL of a public event or content page.",
  "Проверь параметры адреса: UTM, clckid или показ и формат покупки.": "Check the UTM tags, clckid, performance and attendance parameters.",
  "Чтобы выбрать формат покупки, добавь параметр performance.": "Add the performance parameter to select an attendance option.",
  "Один переход не попал в суточный итог": "One click was missing from the daily total",
  "Короткие ссылки Аэлиты": "AELITA short links",
  "Генератор UTM-меток": "UTM tag generator",
  "Ссылка не найдена": "Link not found",
  "Проверка ссылки": "Check link",
  "Сверьте короткий адрес или код.": "Check the short URL or code.",
  "Выпущена Аэлитой": "Created by AELITA",
  "Публичная ссылка": "Public link",
  "Ссылка отключена": "Link disabled",
  "Команда Аэлиты остановила переход по этой ссылке.": "The AELITA team disabled this link.",
  "Переход временно недоступен.": "Redirect temporarily unavailable.",
  "Внешняя короткая ссылка": "External short link",
  "Официальная ссылка": "Official link",
  "Короткая ссылка готова": "Your short link is ready",
  "Сделать короче": "Shorten",
  "Вход пока недоступен": "Sign-in is currently unavailable",
  "Доступ для команды ещё настраивается.": "Team access is being set up.",
  "Перейти к коротким ссылкам": "Go to short links",
  "Кабинет команды пока не настроен.": "The team dashboard isn’t set up yet.",
  "Вход для команды Аэлиты.": "AELITA team sign-in.",
  "Откройте статистику в личном чате с АЭЛИТА CREW.": "Open statistics in your private AELITA CREW chat.",
  "Для входа откройте отчёты в Telegram.": "Open reports in Telegram to sign in.",
  "Войти не удалось. Заново откройте статистику через /stats в CREW.": "Couldn’t sign in. Open statistics again using /stats in CREW.",
  "Вход уже использован. Откройте отчёты заново через CREW.": "This sign-in link has been used. Reopen reports through CREW.",
  "Заявка на рассмотрении.": "Request under review.",
  "В CREW нажмите «Запросить доступ».": "Select Request access in CREW.",
  "Управлять доступом может только владелец.": "Only the owner can manage access.",
  "Все ссылки, включая ссылки без кампании": "All links, including those without a campaign",
  "Пользователь Telegram": "Telegram user",
  "Заявка": "Request",
  "Есть доступ": "Has access",
  "Разрешить": "Allow",
  "Отклонить": "Decline",
  "Отозвать доступ": "Revoke access",
  "Заявок нет. Доступ есть только у вас.": "No requests. Only you have access.",
  "Доступ": "Access",
  "Заявка изменилась.": "The request has changed.",
  "Обновить список": "Refresh list",
  "Выберите кампанию.": "Select a campaign.",
  "Без кампании": "No campaign",
  "Работает": "Active",
  "Отключена": "Disabled",
  "Все ссылки": "All links",
  "По этим условиям ссылок нет.": "No links match these filters.",
  "Все каналы": "All channels",
  "Все статусы": "All statuses",
  "Ссылка не найдена.": "Link not found.",
  "Отметить как ссылку Аэлиты": "Mark as an AELITA link",
  "Отметить как внешнюю": "Mark as external",
  "Отключить": "Disable",
  "Включить": "Enable",
  "Найдена готовая ссылка": "Existing link found",
  "Ссылка выпущена": "Link created",
  "Выпусти первую ссылку для конкретного размещения.": "Create your first link for a specific placement.",
  "Этот адрес отключён или не найден.": "This URL is disabled or couldn’t be found.",
  "Отправь данные с помощью формы на сайте.": "Submit the details using the form on the website.",
  "Форма слишком длинная.": "Form too long.",
  "Открой страницу входа и отправь форму ещё раз.": "Open the sign-in page and submit the form again.",
  "Проверь логин и пароль.": "Check your username and password.",
  "Неверный логин или пароль.": "Incorrect username or password.",
  "Открой кабинет и повтори выход с его страницы.": "Open the dashboard and sign out from there.",
  "Выбери тип ссылки.": "Choose the link type.",
  "Для адресов основного сайта выбери тип «Ссылка Аэлиты».": "Select AELITA link for URLs on the main website.",
  "Не удалось подобрать короткий код. Попробуй ещё раз.": "Couldn’t generate a short code. Try again.",
  "После кодирования адрес длиннее 1600 знаков. Сократите параметры.": "Encoded URL exceeds 1,600 characters. Shorten the parameters.",
  "Код analytics занят разделом статистики.": "The analytics code is reserved for statistics.",
  "Код utm занят генератором меток. Выберите другой код.": "The utm code is reserved for the tag generator. Choose another code.",
  "Для кода используй строчные латинские буквы, цифры и дефис.": "Use lowercase Latin letters, digits and hyphens for the code.",
  "Выбери канал размещения.": "Choose a channel.",
  "Короткая ссылка на этот адрес отключена.": "The short link for this URL is disabled.",
  "Сейчас много запросов. Попробуй ещё раз через минуту.": "Too many requests. Try again in a minute.",
  "Этот код занят. Укажи другой код.": "This code is taken. Enter a different one.",
  "Открой главную страницу и отправь форму ещё раз.": "Open the home page and submit the form again.",
  "Выпуск публичной ссылки временно недоступен": "Public link creation is temporarily unavailable",
  "Сервис временно недоступен. Попробуй ещё раз.": "Service temporarily unavailable. Try again.",
  "Открой кабинет и повтори действие с его страницы.": "Open the dashboard and try again from there.",
  "Адрес назначения временно недоступен.": "The destination is temporarily unavailable.",
  "Неверный код ссылки.": "Invalid link code.",
  "Неверный код или статус.": "Invalid code or status.",
  "Для выгрузки CSV нужно отдельное разрешение владельца.": "CSV export requires separate permission from the owner.",
  "Дата (МСК)": "Date (MSK)",
  "Ссылка": "Link",
  "Кабинет связан. В личной коллекции откройте ссылку и нажмите «Передать в CREW».": "Account connected. Open a link in your personal collection and select Send to CREW.",
  "Для выпуска нужна отдельная авторизация в кабинете команды.": "Creating a link requires a separate team sign-in.",
  "Убрать черновик": "Remove draft",
  "Отвязать кабинет": "Disconnect account",
  "В личном кабинете откройте «Кабинет» → «Для сотрудников» и введите одноразовый код.": "In your personal account, go to Account → For staff and enter your one-time code.",
  "Это позволит передать одну выбранную ссылку. Личная коллекция останется закрытой.": "This lets you send one selected link. The rest of your collection stays private.",
  "Одноразовый код действует 10 минут. Никому его не сообщайте.": "The one-time code is valid for 10 minutes. Keep it private.",
  "Получить новый код": "Get a new code",
  "Получить код": "Get code",
  "← Отчёты CREW": "← CREW reports",
  "Личный кабинет": "Personal account"
});
  Object.assign(words,{
  "Перейти по ссылке":"Follow link", "Открыть напрямую":"Open directly", "Сделать короче":"Shorten further", "Куда ведёт":"Destination",
  "Этот адрес занят разделом AELITA Links.": "This address is reserved for AELITA Links.",
  "Ссылки": "Links",
  "и QR-коды": "and QR codes",
  "Вставьте адрес страницы или проверьте короткую ссылку. QR и UTM работают без интернета.": "Enter a page URL or check a short link. QR codes and UTM tags work offline.",
  "Создать QR-код": "Create QR code",
  "Все параметры UTM": "All UTM options",
  "Без сети доступны QR и UTM. Для сокращения и проверки нужна связь.": "QR codes and UTM tags work offline. Connect to shorten or check a link.",
  "Установить приложение": "Install app",
  "В Safari выберите «Поделиться» → «На экран Домой».": "In Safari, choose Share → Add to Home Screen.",
  "Проверьте адрес и название кампании.": "Check the URL and campaign name.",
  "Укажите ссылку без логина и пароля.": "Enter a URL without credentials.",
  "Скопировано": "Copied",
  "Выделено": "Selected",
  "QR-код для ссылки": "QR code for a link",
  "Укажите полный адрес до сокращения.": "Enter the full URL before shortening.",
  "Скачать для Android": "Download for Android",
  "Открыть в браузере": "Open in browser",
  "Вернуться в AELITA Links": "Back to AELITA Links"
});
  const kind = 'links', pref = 'aelita_' + kind + '_locale_v1';
  const attributes = ['aria-label', 'placeholder', 'title', 'alt'];
  const skip = 'script,style,noscript,code,pre,textarea,template,svg,[contenteditable],[translate=no],[data-untranslated],#ae-locale,.url,.short-code,.ym-hide-content,.raw,[data-admin-content]';
  const original = new WeakMap();
  const url = new URL(location.href);
  const langs=url.searchParams.getAll('lang');
  let choice=langs.length===1&&['ru','en'].includes(langs[0])?langs[0]:null;
  try {
    if(choice) localStorage.setItem(pref,choice);
    else choice=localStorage.getItem(pref);
  } catch {}
  let en = choice==='en' || (choice!=='ru' && /^en/i.test(navigator.language));
  function telegramLanguage(){
    const language=window.Telegram?.WebApp?.initDataUnsafe?.user?.language_code;
    if(!choice && language){en=!/^ru/i.test(language);paint()}
  }
  const word = s => words[s] ?? s;
  function phrase(key) {
    if (words[key]) return words[key];
    if (!/[А-Яа-яЁё]/.test(key)) return key;
    let m = /^(.+?) — AELITA PRODUCTION$/.exec(key);
    if (m && words[m[1]]) return word(m[1]) + ' — AELITA PRODUCTION';
    if ((m = /^Переходы за (\d+) дн\.$/.exec(key))) return 'Clicks in the last '+m[1]+' days';
    if ((m = /^переходов за (\d+) дней$/.exec(key))) return 'clicks in the last '+m[1]+' days';
    if ((m = /^Найдено ссылок: (\d+)(\..+)$/.exec(key))) return 'Links found ' + m[1]+word(m[2]);
    if ((m = /^В копии (\d+) (.+)$/.exec(key))) return 'The backup contains '+m[1]+' '+word(m[2]);
    if ((m = /^(.+?)(\s+[№#]?\s*\d+[\d.-]*)$/.exec(key)) && words[m[1]]) return word(m[1])+m[2].replace('№','No.');
    if ((m = /^(.*?) (заменит предыдущий черновик.+)$/.exec(key))) return m[1]+' '+word(m[2]);
    if ((m = /^Проверьте (utm_\w+)(\..*)$/.exec(key))) return 'Check '+m[1]+word(m[2]);
    if ((m = /^([\d.,: ]+) МСК$/.exec(key))) return m[1]+' MSK';
    if (key.includes(' · ')) return key.split(' · ').map(word).join(' · ');
    return key;
  }
  function change(node,name,value) {
    let saved=original.get(node);
    const previous=saved?.[name];
    const raw=previous?.output===value ? previous.raw : value;
    const key=raw.trim().replace(/\s+/gu,' ');
    const output=en ? raw.replace(/\S[\s\S]*\S|\S/u,()=>phrase(key)) : raw;
    if (value===output) return;
    if(!saved) original.set(node,saved=Object.create(null));
    if (output!==raw) saved[name]={raw,output}; else delete saved[name];
    if(name==='#') {
      const parent=node.parentElement;
      if(parent?.tagName==='OPTION' && !parent.hasAttribute('value'))parent.value=parent.value;
      node.data=output;
    } else node.setAttribute(name,output);
  }
  const paths=new Set([""]);
  function route(a) {
    const href=a.getAttribute('href');
    if(!href || !/^(?:https:\/\/aelita-production\.ru\/|\/(?!\/))/.test(href)) return;
    const u=new URL(a.href);
    if(u.origin!=='https://aelita-production.ru' && !(kind==='mini' && u.origin===location.origin))return;
    const p=u.pathname.replace(/^\/en\//,'/');
    if(paths.has(p.replace(/\/$/,'')))u.pathname=(en?'/en':'')+p;
    else if(/^\/admin\//.test(p)&&kind==='mini') u.searchParams.set('lang',en?'en':'ru');
    else return;
    if(a.href!==u.href) a.href=u.href;
  }
  function tree(node) {
    if(node.nodeType===3) {
      if(node.parentElement&&!node.parentElement.closest(skip)) change(node,'#',node.data);
      return;
    }
    if(node.nodeType!==1||node.closest(skip)) return;
    for(const attr of attributes) if(node.hasAttribute(attr))change(node,attr,node.getAttribute(attr));
    if(node.tagName==='A')route(node);
    for(const child of node.childNodes)tree(child);
  }
  const control=document.createElement('button');
  control.type='button';control.id='ae-locale';
  function paint() {
    document.documentElement.lang=en?'en':'ru';
    const other=en?'ru':'en';
    control.lang=other;control.textContent=other.toUpperCase();
    control.setAttribute('aria-label',en?'Русский':'English');
    tree(document.documentElement);
  }
  control.onclick=()=>{
    en=!en;
    choice=en?'en':'ru';
    if (['/', '/links/', '/qr/', '/utm/', '/telegram/', '/telegram.html','/assets/telegram.html'].includes(location.pathname)){
      try {
        const rest=location.search.slice(1).split('&').filter(v=>v&&!new URLSearchParams(v).has('lang'));
        history.replaceState(history.state,'',location.pathname+'?'+[...rest,'lang='+choice].join('&')+location.hash);
      }catch{}
    }
    try{localStorage.setItem(pref,en?'en':'ru')}catch{}
    paint();
    window.dispatchEvent(new CustomEvent('aelita-locale',{detail:en?'en':'ru'}));
  };
  window.AelitaUI={get en(){return en},text:s=>en?phrase(s):s};
  function init() {
    const header=document.querySelector('header .frame,header.top,.masthead-inner,.topline');
    if(header)header.append(control);else document.body.prepend(control);
    paint();
    telegramLanguage();
    document.getElementById('tg-api')?.addEventListener('load',telegramLanguage,{once:true});
    new MutationObserver(records=>{
      const changes=new Set();
      for(const r of records) {
        if(r.type==='childList') for(const node of r.addedNodes)changes.add(node);
        else changes.add(r.target);
      }
      for(const n of changes) if(n.isConnected) tree(n);
    }).observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:attributes.concat('href')});
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
