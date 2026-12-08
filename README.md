# Tendências do Brasil

Painel com o que está em alta nas buscas do Google no Brasil e em cada um dos 27 estados, e também: vídeos em alta no YouTube, manchetes do Google Notícias, artigos mais lidos da Wikipédia, músicas e podcasts mais ouvidos (Apple), Top 10 da Netflix no Brasil, mais buscados no Mercado Livre e lives da Twitch em português. Um robô (GitHub Actions) atualiza os dados a cada hora e o painel fica publicado no GitHub Pages, sem custo.

## Como colocar no ar (uns 5 minutos, de preferência no computador)

1. No GitHub, crie um repositório **público** chamado `tendencias-brasil`.
2. Clique em **Add file → Upload files** e arraste todo o conteúdo desta pasta, incluindo a pasta `.github`. Depois, confirme em **Commit changes**.
   - Se a pasta `.github` não subir pelo navegador, crie o arquivo à mão: **Add file → Create new file**, digite o nome `.github/workflows/atualizar.yml` e cole o conteúdo do arquivo.
3. Vá em **Settings → Pages**. Em *Source*, escolha **Deploy from a branch**, depois a branch **main** e a pasta **/ (root)**, e salve.
4. Vá em **Actions**, abra **Atualizar tendências** e clique em **Run workflow**. Em 1 ou 2 minutos, todos os estados estarão preenchidos.
5. Abra `https://lealleao.github.io/tendencias-brasil/`. Se quiser, salve na tela inicial do celular.

Se o passo 4 der erro de permissão, vá em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions** e rode de novo.

## YouTube (opcional, gratuito)

1. Em console.cloud.google.com, crie um projeto e ative a **YouTube Data API v3**.
2. Vá em **Credenciais → Criar credencial → Chave de API** e copie a chave.
3. No repositório, vá em **Settings → Secrets and variables → Actions → New repository secret**, com o nome `YT_API_KEY` e a chave como valor.

O YouTube só divulga o ranking do país inteiro, não por estado.

## Mercado Livre (automático; chave só como reserva)

O robô lê a página pública tendencias.mercadolivre.com.br, sem precisar de chave. A chave da API abaixo só é usada se essa página mudar de formato.

1. Entre em developers.mercadolivre.com.br com sua conta do Mercado Livre e vá em **Minhas aplicações → Criar aplicação**.
2. Preencha nome e descrição. Em **URI de redirect**, use `https://lealleao.github.io/tendencias-brasil/`. Não precisa marcar nenhuma permissão especial.
3. Depois de criada, copie o **ID do aplicativo** (Client ID) e a **Chave secreta** (Client Secret).
4. No GitHub, cadastre dois segredos: `ML_CLIENT_ID` e `ML_CLIENT_SECRET`.

## Twitch (opcional, gratuito)

1. Ative a verificação em duas etapas na sua conta da Twitch (a Twitch exige isso para criar aplicativos).
2. Entre em dev.twitch.tv/console e clique em **Registrar seu aplicativo**.
3. Nome: `tendencias-brasil`. URL de redirecionamento OAuth: `http://localhost`. Categoria: **Website Integration**. Tipo de cliente: **Confidencial**.
4. Clique em **Gerenciar**, copie o **ID do cliente** e gere um **Novo segredo**.
5. No GitHub, cadastre dois segredos: `TWITCH_CLIENT_ID` e `TWITCH_CLIENT_SECRET`.

Os segredos ficam em **Settings → Secrets and variables → Actions → New repository secret**.

## Arquivos

- `index.html`: o painel.
- `scripts/coletar.py`: busca todas as fontes. Se uma falhar, o painel mantém o último dado bom dela.
- `.github/workflows/atualizar.yml`: roda o coletor a cada hora e salva o resultado.
- `data/trends.json`: os dados que o painel lê, regravados a cada hora.

Para mudar a frequência, edite a linha `cron` do workflow. Por exemplo, `"17 */3 * * *"` roda a cada 3 horas.
