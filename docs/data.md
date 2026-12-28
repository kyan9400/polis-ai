# Словарь данных

## Журнал действий (audit_log)

|Поле|Тип|Обязательно|
|---|---|---|
|id|int8|Да|
|claim_id|uuid|Да|
|revision|int8|Да|
|actor|uuid|Нет|
|action|text|Да|
|trace_id|uuid|Да|
|created_at|timestamptz|Да|

## Дела (checks)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|revision|int8|Да|
|ruleset_id|uuid|Да|
|complete|bool|Да|
|created_at|timestamptz|Да|

## Проверки (chunks)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|document_id|uuid|Да|
|seq|int4|Да|
|page|int4|Да|
|part|int4|Да|
|body|text|Да|
|embedding|vector|Да|
|tokens|tsvector|Нет|

## Фрагменты поиска (claims)

|Поле|Тип|Обязательно|
|---|---|---|
|id|uuid|Да|
|number|int8|Да|
|department_id|uuid|Да|
|assigned_to|uuid|Да|
|expert_id|uuid|Нет|
|state|stage|Да|
|revision|int8|Да|
|due_at|timestamptz|Да|
|created_at|timestamptz|Да|

## Ручные исправления (corrections)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|field_id|uuid|Да|
|revision|int8|Да|
|value|text|Да|
|reason|text|Да|
|actor|uuid|Да|
|created_at|timestamptz|Да|

## Подразделения (departments)

|Поле|Тип|Обязательно|
|---|---|---|
|id|uuid|Да|
|name|text|Да|

## Документы (documents)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|id|uuid|Да|
|kind|text|Да|

## Черновики (drafts)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|revision|int8|Да|
|body|text|Да|
|author|uuid|Да|

## Распознанные поля (fields)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|id|uuid|Да|
|document_id|uuid|Да|
|seq|int4|Да|
|page|int4|Да|
|name|text|Да|
|raw_value|text|Нет|
|fragment|text|Да|
|confidence|numeric|Нет|

## Замечания (findings)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|revision|int8|Да|
|code|text|Да|
|field_id|uuid|Нет|
|blocking|bool|Да|

## Полученные события (inbox)

|Поле|Тип|Обязательно|
|---|---|---|
|consumer|text|Да|
|event_id|uuid|Да|
|received_at|timestamptz|Да|

## Задания (jobs)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|revision|int8|Да|
|task|text|Да|
|attempts|int4|Да|
|status|text|Да|
|next_at|timestamptz|Да|
|lease_until|timestamptz|Нет|

## Права сотрудников (memberships)

|Поле|Тип|Обязательно|
|---|---|---|
|department_id|uuid|Да|
|user_id|uuid|Да|
|role|role_code|Да|
|active|bool|Да|

## Исходящие события (outbox)

|Поле|Тип|Обязательно|
|---|---|---|
|id|uuid|Да|
|claim_id|uuid|Да|
|revision|int8|Да|
|topic|text|Да|
|trace_id|uuid|Да|
|created_at|timestamptz|Да|
|sent_at|timestamptz|Нет|

## Квитанции команд (requests)

|Поле|Тип|Обязательно|
|---|---|---|
|actor|uuid|Да|
|operation|text|Да|
|key|uuid|Да|
|fingerprint|bytea|Да|
|claim_id|uuid|Да|
|revision|int8|Да|
|created_at|timestamptz|Да|

## Наборы правил (rulesets)

|Поле|Тип|Обязательно|
|---|---|---|
|id|uuid|Да|
|label|text|Да|
|spec|jsonb|Да|

## Пользователи (users)

|Поле|Тип|Обязательно|
|---|---|---|
|id|uuid|Да|
|subject|text|Да|
|enabled|bool|Да|

## Версии документов (versions)

|Поле|Тип|Обязательно|
|---|---|---|
|claim_id|uuid|Да|
|document_id|uuid|Да|
|seq|int4|Да|
|object_key|uuid|Да|
|object_version|text|Да|
|sha256|text|Да|
|bytes|int4|Да|
|pages|int4|Да|
|mime|text|Да|
|created_at|timestamptz|Да|
