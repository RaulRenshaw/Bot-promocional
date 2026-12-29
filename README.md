# PromoBot — base inicial

Projeto de automação de ofertas com coletores, pontuação, publicação no Telegram e API inicial de dashboard.

## Requisitos
- Python 3.11+
- Credenciais próprias e acesso aprovado aos programas oficiais de afiliados.

## Instalação
1. Crie e ative um ambiente virtual.
2. `pip install -r requirements.txt`
3. Copie `.env.example` para `.env` e preencha as credenciais.
4. Execute `python run_worker.py` para iniciar a coleta/publicação.
5. Em outro terminal, execute `python run_api.py` e abra `http://127.0.0.1:8000/docs`.

## Configuração e arquitetura
- `APP_ENV` aceita `development`, `test` ou `production`; por padrão, a API usa reload apenas em desenvolvimento.
- `LOG_LEVEL`, `API_HOST` e `API_PORT` controlam logging e bind da API.
- Logs da aplicação são emitidos em JSON para stdout/stderr.
- A configuração fica em `app/config.py`; erros comuns e logging compartilhado ficam em `app/core/`.
- Não coloque credenciais em `.env.example` nem em arquivos versionados. `.env` é local e ignorado pelo Git.
- Consulte `docs/decisoes-arquitetura.md` para limites e decisões desta etapa.

## Estado das integrações
- Shopee: adaptador migrado do `botNovo.py`; validar credenciais e resposta atual da API antes de produção.
- Mercado Livre: estrutura criada, falta habilitar e implementar o fluxo oficial de afiliados disponível para a conta.
- Amazon: estrutura criada, falta acesso aprovado à Product Advertising API e configuração de afiliado.
- Telegram: publicação automática implementada.
- WhatsApp e Instagram: próximos adaptadores; usar APIs oficiais e respeitar permissões, políticas e limites.

## Importante
A pontuação atual mede completude e qualidade básica dos dados. Ela **não comprova desconto**. Para classificar desconto real, será necessário armazenar histórico de preços confiável. O worker inicial também não deve ser considerado pronto para produção: faltam limites globais por dia, fila de tarefas, retentativas com backoff, autenticação do dashboard, testes e observabilidade.
