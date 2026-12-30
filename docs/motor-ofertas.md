# Etapa 4 — Motor de ofertas

## Sinais e pesos padrão

| Sinal | Peso | Evidência usada |
| --- | ---: | --- |
| Competitividade de preço | 30 | Posição relativa entre preços positivos retornados na mesma busca e marketplace. Não compara produtos equivalentes garantidos nem o mercado todo. |
| Histórico de preço | 25 | Número de observações persistidas anteriores, até cinco. |
| Relevância | 15 | Proporção de tokens da palavra-chave encontrados no título. |
| Qualidade dos dados | 10 | Título e preço válidos, imagem HTTPS e link HTTPS bem formado. |
| Disponibilidade | 10 | Só pontua quando a integração informa explicitamente `available`; ausência de dado não é tratada como estoque confirmado. |
| Histórico de publicação | 10 | Maior pontuação para produto sem publicação prévia; cooldown ativo bloqueia publicação. |

Os pesos ficam em variáveis `SCORE_WEIGHT_*` e precisam somar 100; a configuração é validada na inicialização. O threshold é `MIN_OFFER_SCORE`. A interface para ajustar pesos ainda não existe e fica para a Etapa 8.

## Aprovação, deduplicação e republicação

Título muito curto/ausente, preço não positivo ou link sem HTTPS/host bloqueiam a aprovação. A unicidade do produto continua protegida pelo banco por marketplace e ID externo; o worker elimina o mesmo produto repetido dentro de um ciclo. Cada observação grava `Offer`, `AffiliateLink` e `PriceHistory` em uma transação.

Produto já publicado só pode voltar ao canal se o preço observado cair pelo menos `MIN_PRICE_DROP_PERCENT` em relação ao preço da última publicação bem-sucedida e passar o cooldown `MIN_REPUBLICATION_INTERVAL_HOURS`. Uma chave idempotente por observação e canal impede registrar/publicar a mesma tentativa mais de uma vez. A regra acompanha o preço armazenado; não chama essa diferença de desconto nem inventa preço anterior.

Cada produto guarda `score_breakdown` e `score_reasons`. A listagem do dashboard inclui esses campos e `/dashboard/products/{id}/price-history` expõe até 500 observações.

## Códigos de decisão

- `title_missing_or_too_short`, `price_missing_or_invalid`, `affiliate_link_invalid`: bloqueio por dado essencial inválido.
- `price_comparison_unavailable`, `price_history_insufficient`, `availability_unverified`: sinal ausente que recebe zero pontos.
- `keyword_not_found_in_title`, `offer_unavailable`: sinal informativo que reduz a pontuação.
- `publication_cooldown_active`, `republication_price_or_cooldown_rule`: republicação bloqueada pelas regras de intervalo/preço.
- `score_below_threshold` ou `score_meets_threshold`: resultado contra o threshold configurado.

## Limitações

Preço peer-to-peer nesta etapa é um sinal aproximado porque a busca pode retornar itens não idênticos. Shopee não fornece disponibilidade no `Offer` atual e recebe zero nesse componente; no Mercado Livre ela vem de `available_quantity`, um valor aproximado. Links são validados estruturalmente, não por uma requisição HTTP nem pela confirmação do programa afiliado. Nenhuma pontuação comprova desconto.
