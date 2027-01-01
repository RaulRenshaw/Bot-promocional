# PromoBot — base inicial

Projeto de automação de ofertas com coletores, pontuação, publicação no Telegram e API inicial de dashboard.

## Requisitos
- Python 3.11+
- Credenciais próprias e acesso aprovado aos programas oficiais de afiliados.

## Instalação
1. Crie e ative um ambiente virtual.
2. `pip install -r requirements.txt`
3. Copie `.env.example` para `.env` e preencha as credenciais.
4. Execute `alembic upgrade head` para criar/atualizar o esquema do banco.
5. Execute `python run_worker.py` para iniciar a coleta e o processador da fila.
6. Em outro terminal, execute `python run_api.py` e abra `http://127.0.0.1:8000/` para o dashboard ou `/docs` para a API.

Para executar os testes automatizados, instale `pip install -r requirements-dev.txt` e rode `python -m pytest`.

## Configuração e arquitetura
- `APP_ENV` aceita `development`, `test` ou `production`; por padrão, a API usa reload apenas em desenvolvimento.
- `LOG_LEVEL`, `API_HOST` e `API_PORT` controlam logging e bind da API.
- Logs da aplicação são emitidos em JSON para stdout/stderr.
- A configuração fica em `app/config.py`; erros comuns e logging compartilhado ficam em `app/core/`.
- Não coloque credenciais em `.env.example` nem em arquivos versionados. `.env` é local e ignorado pelo Git.
- Consulte `docs/decisoes-arquitetura.md` para limites e decisões desta etapa.
- O esquema é versionado com Alembic. API e worker recusam iniciar se as migrações estiverem pendentes.
- Para PostgreSQL, instale/execute um servidor e defina `DATABASE_URL`; SQLite continua como padrão local.

## Estado das integrações
- Shopee: usa a Open API de Afiliados GraphQL; credenciais, permissões, paginação e resposta real ainda precisam ser validadas com a conta.
- Mercado Livre: busca pela API de desenvolvedores com token de aplicação (`ML_CLIENT_ID` e `ML_CLIENT_SECRET`) e link com o `matt_tool` da conta (`ML_AFFILIATE_TOOL_ID`). Sem os três valores, fica desativado. O acesso da aplicação à busca (há relatos de HTTP 403) e a atribuição de comissão ainda precisam ser validados com a conta real.
- Amazon: coletor preparado para Creators API; exige conta Associates aceita, acesso aprovado, novas credenciais e Partner Tag brasileiro. As antigas chaves PA-API não são usadas.
- Telegram: publicação automática pela fila persistente, com retentativa limitada.
- WhatsApp: adaptador Cloud API; requer destinatário com opt-in, token e template aprovado com um parâmetro de corpo. Sem esses dados fica desativado.
- Instagram: adaptador de publicação de imagem; requer conta profissional elegível, permissões, token e URL pública para a imagem.

Consulte `docs/integracoes-marketplaces.md` para detalhes e pendências de validação por marketplace.
Consulte `docs/motor-ofertas.md` para pesos, regras de republicação e interpretação da pontuação.
Pesos do motor podem ser configurados por `SCORE_WEIGHT_*` no `.env` e devem somar 100; o resultado e seus motivos ficam persistidos e são retornados pela API. `MIN_REPUBLICATION_INTERVAL_HOURS` é aplicado mesmo após uma queda de preço. `MAX_POSTS_PER_CHANNEL_PER_DAY=0` não impõe limite adicional por canal. `MAX_PRICE_AGE_HOURS` cancela itens da fila com observação de preço antiga; `PRE_PUBLISH_MAX_PRICE_INCREASE_PERCENT` controla quanto o preço pode subir desde a oferta enfileirada antes que ela seja cancelada.

## Importante
A pontuação atual mede qualidade e sinais observados. Ela **não comprova desconto**. O worker mantém uma fila no banco e retenta falhas temporárias até cinco vezes com backoff. O dashboard pede `ADMIN_API_KEY` quando configurada; em produção ela é obrigatória. Métricas de clique/conversão só aparecem quando importadas de fonte real ou registradas via endpoint autenticado.

## Dashboard e endpoints operacionais

- `GET /`: dashboard local, com produtos, publicações, fila e analytics.
- `GET /health` e `GET /health/ready`: liveness e conexão com o banco.
- `GET /dashboard/summary`, `/dashboard/products`, `/dashboard/publications`, `/dashboard/jobs` e `/dashboard/analytics`: dados do painel; envie `X-Admin-Key` se `ADMIN_API_KEY` estiver definida.
- `GET /dashboard/collection-runs`: duração, contagens e falhas por marketplace e termo de busca.
- `GET /dashboard/integrations`: mostra se os campos de configuração estão preenchidos. `configured_unverified` não confirma acesso nem permissões na plataforma.
- `POST /dashboard/shopee/bulk-csv`: recebe CSV UTF-8 em streaming com até 100.000 linhas e 250 MB; exige `title`, `sale_price`/`price` e `product_short link`/`affiliate_url` de domínio Shopee. `image_link`, `itemid`, `product_link`, `shop_id` e `global_category3` são opcionais. Aplica pontuação relativa aos dados do arquivo e enfileira até 20 ofertas para Telegram. Como os dados vêm do CSV, não são uma confirmação de preço ao vivo pela Shopee.
- Produtos e publicações aceitam `limit`/`offset`; publicações também aceitam filtros `status`, `channel` e `q`.
- `POST /dashboard/analytics/metrics`: registra métricas observadas (`metric_name`, `value`, fonte e associação opcional).
- A coleta roda a cada `POLL_INTERVAL_MIN` durante o intervalo ativo. A fila de publicação é processada separadamente a cada 15 segundos. PostgreSQL usa `FOR UPDATE SKIP LOCKED`; todos os bancos usam uma reivindicação condicional para evitar que workers concorrentes enviem a mesma linha da fila.

## Docker e backup

Copie `.env.example` para `.env` e defina `POSTGRES_PASSWORD` e `ADMIN_API_KEY` antes de iniciar `docker compose up --build`; o Compose inicia API, worker e PostgreSQL. Para backup local SQLite, execute `./scripts/backup.ps1`; com PostgreSQL o script usa `pg_dump` e requer `DATABASE_URL` e `pg_dump` disponível. Para restaurar, execute `./scripts/restore.ps1 -BackupFile <arquivo>`; o script pede confirmação porque substitui os dados do destino. Guarde os arquivos de backup fora do repositório.

## Canais Meta

O envio para WhatsApp usa template de mensagem e está bloqueado sem `WHATSAPP_RECIPIENT_OPTED_IN=true`. A configuração envia um parâmetro de texto no corpo, então o template aprovado deve conter esse marcador. Instagram exige imagem acessível publicamente para a API. A integração ainda precisa ser validada com as credenciais e permissões reais da conta.

## Publicação manual de link do Mercado Livre

Configure `MANUAL_POST_API_KEY` com um segredo mantido apenas no `.env`. Com a API rodando e o Telegram configurado, envie um `POST` para `/offers/manual/mercado-livre/publish` com o header `X-Manual-Post-Key` e JSON contendo `title`, `price`, `affiliate_url` e, opcionalmente, `image_url`. O endpoint aceita URLs HTTPS de domínios Mercado Livre (`mercadolivre.com.br`, `mercadolibre.com` ou `meli.la`), grava a oferta e seu histórico, calcula a pontuação e publica no Telegram. A pontuação é informativa neste caminho manual; o envio solicitado não é bloqueado pelo limite automático de scoring.

Exemplo:

```bash
curl -X POST http://127.0.0.1:8000/offers/manual/mercado-livre/publish \
  -H 'Content-Type: application/json' \
  -H 'X-Manual-Post-Key: SUA_CHAVE_MANUAL' \
  -d '{"title":"Produto informado por você","price":199.90,"affiliate_url":"https://meli.la/seu-link"}'
```

O PromoBot não consegue confirmar a atribuição de comissão do link. Use o link afiliado copiado do seu portal e publique apenas nos canais permitidos pela sua conta. Proteja a chave e mantenha a API fora de acesso público sem uma camada de autenticação apropriada.

Consulte docs/cupons-e-rastreio.md para cupons manuais, rastreamento por canal (Shopee subIds / Amazon subtag) e redirecionamento proprio.
