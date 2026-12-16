# Загрузка проекта на GitHub

1. Распакуйте архив. Откройте папку parking-practice: в ней должны быть README.md, src, java, data, tests и sql.
2. На github.com войдите в свой аккаунт. Нажмите **New repository**, задайте имя `parking-practice`, выберите нужную видимость и создайте пустой репозиторий. Не добавляйте README и .gitignore автоматически — они уже есть в проекте.
3. Самый простой способ: в пустом репозитории выберите **uploading an existing file**, перетащите всё содержимое папки parking-practice и выполните **Commit changes**. Папки src, java, data, tests, sql и docs должны сохраниться. Не загружайте ZIP как единственный файл.
4. Откройте README на GitHub и проверьте наличие `data/sample_data.json`, `java/src/parking/ParkingApp.java` и `sql/schema.sql`.

Если удобнее Git из терминала:

```sh
git init
git add .
git commit -m "Завершить проект планирования эксплуатации парковки"
git branch -M main
git remote add origin https://github.com/YOUR_LOGIN/parking-practice.git
git push -u origin main
```

Замените YOUR_LOGIN своим именем. Потребуется обычная авторизация GitHub; пароли и токены не нужно записывать в файлы проекта. Если Git попросит имя автора, задайте свои имя и email через `git config user.name` и `git config user.email`.

После загрузки можно добавить ссылку на свой репозиторий в приложение В отчёта. В предоставленном отчёте публикация не заявлена и чужой адрес не указан.
