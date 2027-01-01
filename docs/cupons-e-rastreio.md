# Cupons e rastreamento de cliques (Shopee e Amazon)

Este documento cobre o bloco 1 do roadmap: cupons manuais, rastreamento de cliques e enriquecimento da coleta.

## Cupons

- Tabela `coupons` (migração `0009_coupons_click_tracking`).
- Painel: seção **Cupons das lojas** ou endpoints `GET/POST /dashboard/coupons`, `PATCH/DELETE /dashboard/coupons/{id}` (com `X-Admin-Key`).
- Campo `store`: `shopee`, `amazon`, `mercado_livre` ou vazio (vale para todas as lojas).
- O worker anexa o cupom na legenda de ofertas de Telegram, WhatsApp e feed do Instagram quando `COUPON_AUTO_ATTACH=true`.
- Regra de escolha: apenas cupons ativos e não vencidos; prioriza o cupom da loja específica; em empate, o que vence primeiro.
- Cupom vencido ou inativo é ignorado automaticamente. Cupom não é enviado em Stories (Stories não têm legenda nesta implementação).
- A legenda respeita o limite do canal (1024 no Telegram/WhatsApp, 2200 no Instagram); se o código não couber, o cupom não é anexado.

### Como cadastrar

Pelo painel, seção **Cupons das lojas**, ou:

```bash
curl -X POST http://127.0.0.1:8000/dashboard/coupons \
  -H 'X-Admin-Key: SUA_CHAVE' -H 'Content-Type: application/json' \
  -d '{"code":"SHOPEE10","store":"shopee","discount_text":"R$ 10 OFF","expires_at":"2027-01-31T23:59:00-03:00"}'
```

Cupons são cadastrados manualmente com base no que aparece no painel oficial de cada loja. A Open API de afiliados da Shopee não expõe uma lista oficial de cupons; por isso o cadastro é curado.

## Coleta Shopee enriquecida

O coletor agora pede `commissionRate`, `sales`, `ratingStar`, `priceDiscountRate`, `shopId`, `shopName` e `productCatIds`, além dos campos anteriores. Os dados ficam em `products.meta_json` e aparecem no dashboard de produtos (API `/dashboard/products`).

## Rastreamento por canal

### Shopee (nativo, oficial)

A cada publicação em Telegram/WhatsApp, o worker chama a mutation oficial `generateShortLink` com `subIds: [canal]` e usa o short link devolvido na legenda. O redirecionamento da Shopee carrega `utm_content=<canal>----`, visível no relatório de conversão da Shopee. Se a geração falhar, o worker usa o link original e registra o aviso no log (não bloqueia a publicação).

Configuração: `SHOPEE_SUBIDS_ENABLED=true` (padrão). A Shopee permite até 5 subIds por link, cada um com até 50 caracteres; aqui usamos um por link.

### Amazon (nativo, via Creators API)

- O coletor usa a Creators API (`https://creatorsapi.amazon/catalog/v1/searchItems`) com token OAuth2 client_credentials por versão (`3.1` para o Brasil).
- Requer `AMAZON_PARTNER_TAG`, `AMAZON_CREATOR_CREDENTIAL_ID`, `AMAZON_CREATOR_CREDENTIAL_SECRET` e conta aprovada no Amazon Associados Brasil.
- O link `detailPageURL` precisa ser `https://www.amazon.com.br` e conter `tag=<sua tag>`; itens fora disso são descartados pelo coletor.
- Para atribuição por canal, o worker adiciona `ascsubtag=promobot-<canal>` na URL afiliada (controlado por `AMAZON_SUBTAG_ENABLED=true`). A presença desse parâmetro no relatório da Amazon precisa ser confirmada na conta real após a primeira venda/clique.
- Diagnóstico: `GET /dashboard/integrations/amazon/test?keyword=air+fryer` (ou botão **Testar Amazon** no painel) retorna `configured`, `ok`, `offers_found`, `offers_with_tag` e amostras. Hoje retorna `configured=false` porque as credenciais não estão no `.env`.

## Redirecionamento próprio (`/r/{token}`)

- Tabelas `tracked_links` e `link_clicks`.
- Endpoint público `GET /r/{token}` registra data, canal (via link), user-agent, referrer e hash SHA-256 do IP com salt (`TRACKING_IP_SALT`) e responde `302` para o destino.
- **Desligado por padrão** (`TRACKING_REDIRECT_ENABLED=false`) porque depende de um domínio público HTTPS apontando para a API. Sem ele, as legendas usam o link nativo da loja com atribuição por canal; o endpoint `/r/{token}` funciona localmente para teste e fica pronto para quando houver domínio.
- Para ativar depois: aponte um subdomínio (ex.: `link.seudominio.com.br`) para a API atrás de HTTPS, defina `TRACKING_REDIRECT_ENABLED=true`, `PUBLIC_BASE_URL=https://link.seudominio.com.br` e um `TRACKING_IP_SALT` aleatório. Os links passam a ser `https://link.seudominio.com.br/r/<token>` redirecionando para o link já atribuído da loja.
- O painel mostra cliques próprios por canal e top produtos em `/dashboard/tracking` e inclui `clicks_by_channel`/`total_clicks` em `/dashboard/analytics`. Vendas e comissões continuam vindo dos relatórios oficiais de cada loja.

## O que foi validado

- `pytest`: 17 testes passando (cupons, escolha por loja/validade, limite de legenda, atribuição Amazon/Shopee, fallback, tracked link, fluxo de publicação com cupom e link rastreado).
- API ao vivo (`127.0.0.1:8000`): CRUD de cupons, cupom ativo selecionado para oferta Shopee, cupom inativo ignorado, cupom de outra loja não selecionado, validação de loja inválida.
- `/r/{token}`: 302 correto, clique gravado com canal/referrer, IP apenas em hash, token inexistente 404, limpeza dos dados de teste.
- Shopee real: busca enriquecida retornou 20 ofertas com comissão, vendas, avaliação e loja; `generateShortLink` com `subIds: ["telegram"]` retornou short link cujo redirecionamento contém `utm_content=telegram----`.

## O que ainda depende de você

1. **Amazon**: cadastrar as credenciais no `.env` e rodar o teste ao vivo; confirmar `ascsubtag` no relatório da Amazon após os primeiros cliques/vendas.
2. **Publicação real de ponta a ponta**: o teste de publicação foi feito com os publicadores simulados para não enviar post de teste ao canal público. Para validar no Telegram real sem risco, informe um chat privado de teste (ou autorize um post de teste no canal).
3. **Domínio público** (opcional): só é necessário para ativar o redirecionamento próprio `/r/...`; o rastreio nativo por canal já funciona sem domínio.
