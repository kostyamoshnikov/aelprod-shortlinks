# AELPROD · сборка для Yandex Cloud Functions

Push в main выполняет тесты. Ручной candidate на main дополнительно сохраняет ZIP и SHA256SUMS. verify-live читает публичный домен и сверяет его с выбранным коммитом. Успешные тесты не подтверждают смену рабочей версии. GitHub не получает доступ к облаку.

## Изолированная сборка

В чистой копии main после git apply и локального коммита выполнить в Python 3.12 следующие команды. В CI аналогичные проверки проходят без секретов. Результат dist/aelprod.zip предназначен для Cloud Functions, корневой amvera.yml не включается. Устанавливать старый архив Amvera или весь GitHub-репозиторий не требуется.

    python -m pip install -r requirements.txt -r deploy/yc/requirements.txt httpx==0.28.1
    python -B -m unittest discover -s tests
    node --test tests/test_link_entry.js
    python -B deploy/test_gate.py
    python -B deploy/build_release.py dist
    python -B deploy/verify_release.py dist/aelprod.zip
    (cd dist && sha256sum -c SHA256SUMS)

## Выпуск

Проверить apk-sync, резервную копию и изолированный стенд. Обработчик cloud_function.handler. Сохранить параметры действующей базы, ключа и кабинета в облаке. Перенести AELSHORT_CREW_BOT_ID и AELSHORT_CREW_PUBLIC_KEY в окружение из проверенной конфигурации CREW. Указать AELPROD_GATEWAY_HOST без схемы. По умолчанию запись отключена, для обслуживающей версии требуется AELPROD_MODE=serve. Доступ к прямому вызову функции должен оставаться закрытым.

Использовать отдельный тег rc- плюс первые 12 символов SHA. На доверенной машине с yc CLI задать AELPROD_FUNCTION_ID и AELPROD_GATEWAY_HOST из консоли целевого проекта. Для сверки выполнить команду со свежим согласованным снимком SQLite.

    python -B deploy/gate.py --old "$PROD_ID" --new "$RC_ID" --sha "$SHA" --backup "$BACKUP"

Флаги изменения тега допустимы только после согласования, проверки отката, завершения предыдущих записей и фактического исключения параллельной записи в разные базы. Учитывать GET со счётчиками. Сценарий сам не выполняет синхронизацию, блокировку или изменение DNS. После появления новых записей откатывать только на совместимый код с актуальной базой.

    python -B deploy/verify_release.py dist/aelprod.zip --gateway
    python -B deploy/verify_release.py dist/aelprod.zip --live
    python -B deploy/watch.py --samples 30 --interval 10 --sha "$SHA"

Проверить HTTPS, RU/EN, короткие ссылки, UTM, QR, кабинет и CREW. Не сохранять рабочие снимки, токены и ключи в репозитории или CI.
