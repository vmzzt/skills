# Contract shapes (copy and adapt)

## Problem details (RFC 9457), content type `application/problem+json`

```json
{
  "type": "https://<your-docs>/errors/insufficient-funds",
  "title": "Insufficient funds",
  "status": 422,
  "detail": "Balance is lower than the requested amount.",
  "instance": "/transfers/7f3c",
  "code": "INSUFFICIENT_FUNDS",
  "errors": [{ "field": "amount", "code": "TOO_HIGH" }]
}
```

`code` is the stable machine key; `title` and `detail` are for humans and may change. Never put the
user's data, stack traces, SQL or hostnames in any field.

## Cursor pagination

Request: `GET /orders?page_size=50&page_token=<opaque>`
Response:
```json
{ "items": [ ... ], "next_page_token": "<opaque or empty when last page>" }
```
Rules: token is opaque (encode sort key and direction, sign or encrypt if it reveals data); page size
default and max documented; sort is stable (tie-break by id); filters in the token must match the
request (reject a token used with different filters). Total count only if cheap and documented as
approximate.

## Deprecation headers

```
Deprecation: @1767225600            (RFC 9745: structured date, the moment it is deprecated)
Sunset: Wed, 30 Jun 2027 23:59:59 GMT   (RFC 8594: when it stops working)
Link: <https://<your-docs>/deprecations/v1-orders>; rel="deprecation"
```
Sunset is never earlier than Deprecation.

## Event envelope (CloudEvents 1.0 attributes)

```json
{
  "specversion": "1.0",
  "id": "c1b2...",
  "source": "/billing",
  "type": "billing.invoice.paid.v1",
  "time": "2026-12-08T13:00:00Z",
  "subject": "invoice/123",
  "dataschema": "https://registry.example.com/schemas/billing.invoice.paid/v1",
  "datacontenttype": "application/json",
  "data": { "invoice_id": "123", "amount_minor": 1990, "currency": "BRL" }
}
```

## Compatibility quick table

| Change | Request side | Response side |
|---|---|---|
| Add optional field | safe | safe (clients ignore unknown) |
| Add required field | BREAKING | safe |
| Remove field | safe if server ignores it | BREAKING |
| Rename field | BREAKING | BREAKING |
| Change type | BREAKING | BREAKING |
| Add enum value | safe | BREAKING unless clients tolerate unknown |
| Remove enum value | BREAKING | safe for readers, breaking for writers |
| Narrow validation (max length smaller) | BREAKING | n/a |
