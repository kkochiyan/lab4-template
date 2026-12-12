# ЛР4. Бронирование отелей, вариант v2

В Yandex Managed Kubernetes работают четыре сервиса и PostgreSQL. Входящий HTTP-трафик идёт через Traefik и Ingress gateway. Для тестирования используйте только учебные данные. У каждого из сервисов Reservation, Payment и Loyalty своя база и роль. Gateway обращается к ним через внутренние Kubernetes Service.

## Подготовка кластера

Нужны kubectl, Helm, yc и подключённый контекст yc-rsoi-lab4. Проверьте адрес кластера перед изменениями. Команды для первого развёртывания выполняются из корня проекта.

```bash
kubectl config use-context yc-rsoi-lab4
kubectl get nodes
kubectl create namespace rsoi-lab4
bash helm/postgres/create-secrets.sh rsoi-lab4
helm upgrade --install postgres helm/postgres -n rsoi-lab4 --wait --timeout 5m
helm upgrade --install traefik traefik --repo https://traefik.github.io/charts \
  --version 43.2.0 -n traefik --create-namespace --wait \
  --set ports.websecure.expose.default=false --set providers.kubernetesCRD.enabled=false \
  --set providers.kubernetesIngress.enabled=true \
  --set 'providers.kubernetesIngress.namespaces[0]=rsoi-lab4' \
  --set 'providers.kubernetesIngress.namespaces[1]=traefik'
```

До установки приложений нужен Secret dockerhub-pull типа kubernetes.io/dockerconfigjson в rsoi-lab4 для приватного репозитория kkochiyan/rsoi-lab4. Используйте отдельный токен Docker Hub с правами Read. Если он истёк, обновите Secret до следующей сборки или пересоздания подов.

## Непрерывное развёртывание

Включите Actions в форке GitHub. Добавьте DOCKERHUB_TOKEN с правами Read & Write через gh secret set DOCKERHUB_TOKEN -R kkochiyan/lab4-template. Из авторизованного аккаунта администратора выполните ./scripts/configure-ci.sh. Скрипт создаёт роль в rsoi-lab4 и сохраняет в GitHub Secret KUBE_CONFIG конфигурацию с временным токеном на запрошенные 6 часов. Запускайте скрипт повторно перед новой сессией. Роль может управлять приложениями и секретами в этом пространстве имён. Не выдавайте доступ недоверенным workflow.

В dev и pull request выполняются сборка, модульные тесты и проверка Helm. В master после успешных сборок образы публикуются с тегами вида loyalty-<SHA>. Helm запускает миграции и обновляет сервисы. После готовности Gateway GitHub Classroom запускает коллекцию Newman через публичный Ingress. PostgreSQL и Traefik устанавливаются отдельно.

## Проверка

```bash
kubectl -n rsoi-lab4 get deployment,pods,ingress
export BASE_URL="http://$(kubectl -n rsoi-lab4 get ingress gateway -o jsonpath='{.status.loadBalancer.ingress[0].ip}')"
curl -fsS "$BASE_URL/manage/health"
curl -fsS "$BASE_URL/api/v1/hotels?page=1&size=1"
# Нужен newman 6.2.3. Сценарий дважды отключает Loyalty и меняет тестовые данные.
./scripts/test-script.sh v2 loyalty rsoi-lab4
```

Если прямой доступ с Mac недоступен, в другом терминале запустите kubectl -n traefik port-forward svc/traefik 18080:80 и задайте BASE_URL=http://127.0.0.1:18080. Не запускайте две копии тестов одновременно. После прерывания проверьте, что у Loyalty одна готовая реплика.

После сдачи отзовите токены и проверьте расходы за кластер, балансировщик, внешние IP и диски. Удаление диска уничтожит данные PostgreSQL.

## Одноразовый исполнитель для деплоя

Сборки проходят на GitHub. Задание Autograding для master выполняется в отдельном Kubernetes Job внутри кластера. Внутренний адрес API проверяется по сертификату kube-root-ca.crt. Тесты обращаются к публичному IP Ingress. Внешний доступ от компьютера проверяйте отдельно.

Для каждого нового запуска и каждой повторной попытки нужен один ручной старт исполнителя. Перед ним проверьте код workflow, список ожидающих заданий и актуальность KUBE_CONFIG и dockerhub-pull. На Mac должны быть доступны Python 3, kubectl с контекстом yc-rsoi-lab4 и gh с правами администратора своего репозитория.

1. Дождитесь успешной публикации всех четырёх образов и статуса queued у Autograding.
2. Возьмите числовой RUN_ID из ссылки Actions вида /actions/runs/RUN_ID.
3. Из проверенной копии master выполните команду ниже, заменив RUN_ID числом.

```bash
python3 scripts/start-runner.py RUN_ID
```

Скрипт сверяет ветку, репозиторий, коммит и метку попытки. GitHub выдаёт регистрацию JIT для одной задачи. Контейнер запускается без прав root, сокета Docker и автоматически смонтированного токена. По завершении Job удаляется через минуту. Если задание прервано, проверьте список runners в настройках GitHub и задания kubectl -n rsoi-lab4 get jobs. Не подтверждайте в это время запуск непроверенного кода из внешних PR.
