# Photo Library

Gerenciador fotográfico local-first que você opera pelo **Codex** e visualiza no navegador. Uma foto pode pertencer a N álbuns virtuais (tags) sem duplicar o arquivo. Nenhuma conta online, API de IA paga ou serviço remoto é necessário para as funcionalidades básicas.

## Instalação

Requisitos: Python 3.10+ (3.12 recomendado), Git e ExifTool para incorporar tags nos arquivos compatíveis. ExifTool precisa estar no PATH: [site oficial](https://exiftool.org/).

### Windows (PowerShell)

```powershell
git clone https://github.com/joaoeymard/photo-library.git
cd photo-library
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test,heic]"
photo serve
```

Se a política do PowerShell impedir a ativação, não altere a segurança do computador: use diretamente `.\.venv\Scripts\python.exe -m pip install -e ".[test,heic]"` e `.\.venv\Scripts\python.exe -m photo_library.cli serve`.

### Linux / macOS

```bash
git clone https://github.com/joaoeymard/photo-library.git
cd photo-library
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[test,heic]"
photo serve
```

Para ExifTool, no Debian/Ubuntu instale `libimage-exiftool-perl`; no macOS pode usar `brew install exiftool`. No Windows, siga a instalação oficial e adicione ao PATH. Confira com `exiftool -ver` e `photo stats`.

Abra **http://127.0.0.1:8765**. Em outro terminal, na mesma pasta, inicie o Codex com `codex`. Ele lerá o AGENTS.md e a skill do projeto.

## Uso

```bash
photo scan --path "D:/Fotos"
photo stats
photo tags list
photo search "Viagem SC" --tag "Natureza"
photo suggest
photo suggestions
photo duplicates --similarity 98
```

No painel, cadastre bibliotecas; navegue por galeria, tags e álbuns; edite, mescle ou apague tags; selecione várias fotos para adicioná-las em lote; revise sugestões e semelhantes; mova fotos para quarentena e restaure. Use Atualizar após comandos CLI.

### Exemplo de comando ao Codex

> Indexe D:/Fotos. Classifique as fotos da viagem de Santa Catarina em 2016 com as tags Viagem SC 2016, Natureza e Praia quando houver evidência. Reutilize as tags existentes. Monte um plano e me mostre para revisão antes de modificar arquivos. Depois mostre fotos parecidas com limiar 98%.

### Plano de tags

Crie um arquivo local em `data/plan.json` (não versionado):

```json
[
  {"id": 1, "add": ["Viagem SC 2016", "Natureza"], "remove": []},
  {"id": 2, "add": ["Praia"], "remove": ["Praias"]}
]
```

```bash
photo apply-plan data/plan.json           # dry-run
photo apply-plan data/plan.json --apply   # gravação, após aprovação
photo tag 1 2 --add "Família"              # dry-run
photo tag 1 2 --add "Família" --apply
photo quarantine 2                       # dry-run
photo quarantine 2 --apply                # cópia verificada + quarentena
photo restore 2 --apply
```

As operações de lote podem concluir parcialmente se um arquivo falhar; as bem-sucedidas ficam no histórico. Reindexe e revise antes de repetir.

## Metadados e portabilidade

- Com ExifTool instalado, grava XMP-dc:Subject e, em JPEG, também IPTC:Keywords. Utiliza uma cópia temporária, valida a leitura e preserva uma cópia anterior em `data/metadata-backups/`.
- Sem ExifTool, ou com formato não suportado para escrita, usa `nome.ext.xmp` ao lado do arquivo. O painel indica esse modo. Um sidecar existente continua sendo usado para manter precedência e evitar divergência.
- A leitura importa XMP/IPTC incorporado e o sidecar de nome completo. Sidecars tradicionais `nome.xmp` ainda não são importados automaticamente (ambiguidade entre RAW/JPEG). A opção HEIC depende do plugin Pillow.
- O índice SQLite é reconstruível para fotos ativas e suas tags: crie um novo diretório de dados e indexe novamente. Tags vazias, histórico, pendências e quarentena exigem backup do diretório de dados.
- Não use as fotos originais para a primeira validação: teste uma cópia pequena e verifique a compatibilidade dos metadados com seu software.
- Não exclua `data/` sem salvar sua quarentena e backups. A restauração mantém uma cópia verificada para recuperação manual.

## Similaridade

SHA-256 identifica bytes idênticos; o fingerprint perceptual DCT de 256 bits compara conteúdo visual. 98% significa no máximo 5 bits divergentes, não 98% de certeza de que são a mesma fotografia. O limiar ajustável de 90–100% e a comparação lado a lado ajudam a decidir. A busca retorna grupos exatos e pares visuais, sem encadear fotos diferentes por transitividade; os resultados são limitados e marcados quando truncados. A recomendação considera resolução, nitidez e tamanho, não estética. Fotos em sequência com movimentos maiores podem exigir limiar menor. Nunca apague só pelo score.

## IA local (opcional)

`photo suggest` usa nomes de subpastas e ano EXIF para sugerir tags. Para classificação por conteúdo, instale `pip install -e ".[ai]"` e obtenha um checkpoint **confiável** compatível com OpenCLIP ViT-B-32. Use um arquivo local; nenhum download de modelo é iniciado pelo projeto:

```bash
photo suggest --visual --checkpoint "/caminho/modelo.pt" --label "Natureza" --label "Praia" --label "Documentos" --min-score 0.30
```

A classificação usa similaridade cosseno de embeddings com tags candidatas. O score não é uma probabilidade. O modelo necessita de vocabulário e limiar calibrados; revise sugestões antes de gravar. O caminho de IA opcional não foi executado neste ambiente por ausência dos pesos e PyTorch.

## Arquitetura

- Python + FastAPI + SQLite + HTML/CSS/JS, sem build de frontend.
- CLI e API usam o mesmo serviço, banco e regras.
- Miniaturas, índice, histórico e quarentena ficam em `data/` (ou use a variável `PHOTO_LIBRARY_DATA`).
- O painel roda somente em loopback, sem autenticação multiusuário. Não use proxy, túnel ou bind público.
- Cadastramento, scan incremental, hash, tags, álbum virtual, sugestões de contexto e visual, busca, quarentena e histórico.

## Testes

```bash
python -m unittest discover -s tests -v
```

Os testes usam somente imagens sintéticas temporárias. O teste de integração ExifTool é pulado quando o executável não está instalado.

## Limites da v0.1 / próximos passos

- Não há exclusão definitiva nem gerenciamento remoto. Não há garantia transacional conjunta entre sistema de arquivos e SQLite em caso de desligamento; os manifests/backups permitem recuperação manual. Não execute operações de escrita concorrentes contra a mesma biblioteca.
- Não há reconhecimento de pessoas, OCR, mapa, vídeo, RAW completo, busca semântica livre ou eventos automáticos.
- Hierarquia de tags, edição em lote com remoção/substituição no painel, cancelamento e retomada de tarefas, watcher de arquivos e reconciliação de fotos movidas ainda estão no roadmap. A CLI já permite adicionar/remover em lote.
- Sugestões rejeitadas podem reaparecer ao recalcular. O painel mostra miniaturas e prévias ampliadas (até 2560 px).
- O scan usa mtime/tamanho e mtime do sidecar para detectar mudanças; uma alteração externa que preserve os mesmos atributos pode exigir novo índice. Desempenho depende do tamanho do acervo; ainda não há benchmark de dezenas de milhares de fotos.
- Gravação incorporada via ExifTool requer validação por formato na máquina de destino; os testes locais deste ambiente validaram sidecar, não ExifTool.

## Contribuições

Quer ajudar a evoluir o projeto? Consulte o [guia de contribuição](CONTRIBUTING.md), as [issues](https://github.com/joaoeymard/photo-library/issues) e o [roadmap](docs/ROADMAP.md).

## Licença

Distribuído sob a [licença MIT](LICENSE).
