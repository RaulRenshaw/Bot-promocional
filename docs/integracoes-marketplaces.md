# Etapa 3 — Integrações com marketplaces

## Shopee

O coletor existente usa a Open API de Afiliados do Brasil via GraphQL e gera a assinatura documentada. A API oficial anuncia acesso a listas de ofertas e geração de short links. As credenciais e a habilitação precisam existir na conta de afiliado. O código atual consulta `productOfferV2`, página 1, limite 20; a documentação detalhada do Explorer depende de login, então a paginação e o contrato atual ainda precisam ser conferidos com a conta autorizada. Nenhuma requisição autenticada foi feita nesta etapa.

## Mercado Livre

O coletor local existente usa a busca pública de itens `sites/MLB/search`, mas só retorna ofertas quando `MELI_AFFILIATE_URL_TEMPLATE` está configurada com um formato autorizado e `{item_id}`. A documentação oficial consultada diz que as APIs de gestão de afiliados não estão disponíveis. Não foi validada uma URL afiliada da conta; sem esse template, o coletor não fornece ofertas publicáveis. Não use permalinks comuns como link afiliado.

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
- Mercado Livre Developers: [Busca de itens](https://developers.mercadolivre.com.br/pt_br/servicos-gerenciamento-de-contatos/itens-e-buscas) e [Crie uma aplicação](https://developers.mercadolivre.com.br/pt_br/convivencia-me1-me2/crie-uma-aplicacao-no-mercado-livre). A segunda página informa que APIs de afiliados não estão disponíveis.
- Amazon Associates: [Creators API](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/introduction), [SearchItems](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/api-reference/operations/search-items), [autenticação e cURL](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/get-started/using-curl), [registro e elegibilidade](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/onboarding/register-for-creators-api), [aviso de depreciação da PA-API 5](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/paapiv5-deprecation).

## Validação pendente

Imports e sintaxe podem ser verificados localmente. A aceitação final de cada integração depende de credenciais autorizadas e de uma busca pequena e controlada; nenhum acesso real foi executado. Shopee ainda precisa de confirmação de paginação e permissões. Mercado Livre precisa de um link afiliado válido, se houver algum formato autorizado disponível à conta. Amazon precisa de elegibilidade, credenciais Creators API e Partner Tag brasileiros. Não declare esses conectores prontos para produção até validar esses pontos.
