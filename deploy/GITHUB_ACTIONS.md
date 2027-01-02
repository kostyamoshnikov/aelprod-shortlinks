> Для aelprod.ru сценарий VPS выведен из workflow. Используйте deploy/YC.md.

# Выкладка AELPROD через GitHub Actions

Вкладка **Actions → AELPROD** показывает результаты тестов для `main`. Кнопка **Run workflow** на ветке `main` запускает тесты и выкладку на VPS. Связь с VPS проверяется по его SSH-ключу. GitHub хранит отдельный ключ выкладки. Пароль кабинета и SQLite хранятся на сервере.

## Подготовка VPS

Команды рассчитаны на Ubuntu 24.04 с публичным IPv4 и входом по SSH. Откройте доступ к SSH, а для сайта и выдачи сертификата — к портам 80 и 443. Загрузите репозиторий или распакуйте архив AELPROD на сервере и перейдите в папку, где есть `service.py` и `deploy/`.

```bash
sudo apt update
sudo apt install -y python3-venv curl openssl nginx certbot python3-certbot-nginx
sudo adduser --disabled-password --gecos '' aelprod-deploy
sudo install -d -o aelprod-deploy -g aelprod-deploy -m 0755 /opt/aelprod/github
sudo install -d -o aelprod-deploy -g aelprod-deploy -m 0700 /home/aelprod-deploy/.ssh
```

На своём устройстве создайте отдельный ключ для GitHub Actions. Если файл с таким именем уже есть, используйте его или выберите новое имя.

```bash
mkdir -p ~/.ssh
ssh-keygen -t ed25519 -N '' -f ~/.ssh/aelprod-actions
cat ~/.ssh/aelprod-actions.pub
```

На VPS добавьте выведенный публичный ключ в `sudoedit /home/aelprod-deploy/.ssh/authorized_keys`. Добавьте перед ключом `restrict` и пробел. Затем установите права файла и настройте доступ к перезапуску сервиса.

```bash
sudo chown aelprod-deploy:aelprod-deploy /home/aelprod-deploy/.ssh/authorized_keys
sudo chmod 600 /home/aelprod-deploy/.ssh/authorized_keys
sudo visudo -f /etc/sudoers.d/aelprod-deploy
```

В `visudo` вставьте одну строку.

```sudoers
aelprod-deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart aelprod.service, /usr/bin/systemctl stop aelprod.service
```

На VPS установите `systemd`-конфигурацию и создайте пароль кабинета при первом запуске. Если приложение уже развёрнуто по инструкции из README, ссылка `current` сначала укажет на эту установку, чтобы к ней можно было вернуться при сбое.

```bash
sudo sh -c 'if [ ! -e /etc/aelprod.env ]; then umask 077; token=$(openssl rand -hex 32) && printf "AELSHORT_ADMIN_TOKEN=%s\n" "$token" > /etc/aelprod.env; fi'
if [ -x /opt/aelprod/.venv/bin/uvicorn ] && [ ! -L /opt/aelprod/github/current ]; then
  sudo -u aelprod-deploy ln -s /opt/aelprod /opt/aelprod/github/current
fi
sudo install -m 644 deploy/aelprod.service /etc/systemd/system/
sudo install -d /etc/systemd/system/aelprod.service.d
sudo tee /etc/systemd/system/aelprod.service.d/github.conf >/dev/null <<'SYSTEMD'
[Service]
WorkingDirectory=/opt/aelprod/github/current
ExecStart=
ExecStart=/opt/aelprod/github/current/.venv/bin/uvicorn service:app --host 127.0.0.1 --port 8765 --workers 1 --no-access-log --no-proxy-headers
SYSTEMD
sudo systemctl daemon-reload
sudo systemctl enable aelprod.service
```

## Подключение GitHub

В **Settings → Secrets and variables → Actions** добавьте переменную `AELPROD_HOST` с публичным IPv4 VPS. В разделе **Secrets** добавьте `AELPROD_SSH_KEY` с содержимым приватного файла `~/.ssh/aelprod-actions` и `AELPROD_SSH_KNOWN_HOSTS` со строкой `IP ssh-ed25519 ПУБЛИЧНЫЙ_КЛЮЧ_СЕРВЕРА`. Откройте для этого настройки закрытого репозитория. [Настройки GitHub Actions](https://github.com/kostyamoshnikov/aelprod-shortlinks/settings/secrets/actions)

Публичный ключ **самого сервера** возьмите из доверенной консоли VPS. В следующей команде подставьте публичный IPv4.

```bash
printf '%s %s\n' 'IP_СЕРВЕРА' "$(cut -d ' ' -f 1,2 /etc/ssh/ssh_host_ed25519_key.pub)"
```

Запустите **Actions → AELPROD → Run workflow** на `main`. Если после перезапуска локальный `/healthz` не ответит, скрипт вернёт предыдущую версию приложения, если она есть. [Запуски AELPROD](https://github.com/kostyamoshnikov/aelprod-shortlinks/actions/workflows/aelprod.yml)

## Публичный адрес

В DNS добавьте запись `A` для `aelprod.ru` на публичный IPv4 VPS. Когда запись заработает, выполните на VPS из папки проекта.

```bash
sudo certbot certonly --nginx --cert-name aelprod.ru -d aelprod.ru --deploy-hook 'systemctl reload nginx' &&
sudo install -m 644 deploy/aelprod.nginx.conf /etc/nginx/conf.d/aelprod.conf &&
sudo nginx -t &&
sudo systemctl reload nginx &&
curl -fsS https://aelprod.ru/healthz
```

Войдите в кабинет под именем `team` с паролем из `AELSHORT_ADMIN_TOKEN` в `/etc/aelprod.env`. Создайте пробную короткую ссылку, откройте её и проверьте счётчик через команду /stats в CREW. [Кабинет AELPROD](https://aelprod.ru/admin/)
