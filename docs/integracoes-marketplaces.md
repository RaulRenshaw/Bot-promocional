# Etapa 3 — Integrações com marketplaces

## Shopee

O coletor existente usa a Open API de Afiliados do Brasil via GraphQL e gera a assinatura documentada. A API oficial anuncia acesso a listas de ofertas e geração de short links. As credenciais e a habilitação precisam existir na conta de afiliado. O código atual consulta `productOfferV2`, página 1, limite 20; a documentação detalhada do Explorer depende de login, então a paginação e o contrato atual ainda precisam ser conferidos com a conta autorizada. Nenhuma requisição autenticada foi feita nesta etapa.

## Mercado Livre

O coletor usa `GET https://api.mercadolibre.com/sites/MLB/search` com token de aplicação (`client_credentials`), mantido em memória até perto da expiração. O link é o `permalink` do anúncio com `matt_tool={ML_AFFILIATE_TOOL_ID}`, `matt_word=`, `matt_source=google` e `matt_campaign=ML-BOT`. Preencha `ML_CLIENT_ID`, `ML_CLIENT_SECRET` e `ML_AFFILIATE_TOOL_ID`; sem os três, o coletor não faz chamadas.

Pontos ainda não confirmados, a validar com a conta real antes de publicar:

- **Acesso à busca:** desenvolvedores relatam HTTP 403 em `/sites/MLB/search` mesmo com token válido. Nesse caso a coleta registra `mercado_livre_search_forbidden` (visível em `/dashboard/collection-runs`) e os outros marketplaces continuam.
- **Token de aplicação:** a página oficial de autenticação descreve só `authorization_code` e `refresh_token`; o uso de `client_credentials` é relatado por terceiros.
- **Comissão:** o Mercado Livre não documenta os parâmetros `matt_*`. Compare com um link gerado no painel de afiliados e confirme que um clique aparece nas métricas.

`original_price` e `sold_quantity` são levados no `Offer`, mas ainda não são persistidos nem usados na pontuação ou na legenda.

## Amazon

O adaptador agora usa **Creators API**, com OAuth 2.0 client credentials, `SearchItems`, locale brasileiro e o `detailPageURL` retornado pela Amazon. Aceita somente links HTTPS para o marketplace configurado que contenham o Partner Tag da configuração. Token é mantido em memória até perto da expiração; credenciais não são registradas.

Para habilitar, a conta precisa estar aceita no Amazon Associates do marketplace correspondente e ter acesso aprovado à Creators API. A documentação lista 10 vendas qualificadas nos últimos 30 dias entre os pré-requisitos. Depois de obter credenciais atuais, preencher no `.env`:

```env
AMAZON_PARTNER_TAG=
AMAZON_CREATOR_CREDENTIAL_ID=
AMAZON_CREATOR_CREDENTIAL_SECRET=
AMAZON_CREATOR_VERSION=3.1
AMAZON_MARKETPLACE=www.amazon.com.br
```

As antigas `AMAZON_ACCESS_KEY` e `AMAZON_SECRET_KEY` são credenciais da PA-API e não autenticam a Creators API. Elas ficam no modelo de configuração apenas para compatibilidade, mas o novo coletor não as usa. Quando o token ou a conta não tiverem acesso, a integração falha com erro tipado; não foi feita chamada autenticada para validar permissões.

## Evidências e limitações

- Shopee Help Center: [API Access](https://help.shopee.sg/portal/10/article/191702-API-Access) lista produtos/ofertas e short links; o Explorer brasileiro autenticado não foi acessível para esta revisão.
- Mercado Livre Developers: [Itens e buscas](https://developers.mercadolivre.com.br/en_us/items-and-searches) e [Autenticação e autorização](https://developers.mercadolivre.com.br/pt_br/autenticacao-e-autorizacao). Relato do 403: [mercado-livre-cli](https://github.com/Santosl2/mercado-livre-cli).
- Amazon Associates: [Creators API](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/introduction), [SearchItems](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/api-reference/operations/search-items), [autenticação e cURL](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/get-started/using-curl), [registro e elegibilidade](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/onboarding/register-for-creators-api), [aviso de depreciação da PA-API 5](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/paapiv5-deprecation).

## Validação pendente

Imports e sintaxe podem ser verificados localmente. A aceitação final de cada integração depende de credenciais autorizadas e de uma busca pequena e controlada; nenhum acesso real foi executado. Shopee ainda precisa de confirmação de paginação e permissões. Mercado Livre precisa confirmar o acesso à busca e a atribuição do link afiliado. Amazon precisa de elegibilidade, credenciais Creators API e Partner Tag brasileiros. Não declare esses conectores prontos para produção até validar esses pontos.
