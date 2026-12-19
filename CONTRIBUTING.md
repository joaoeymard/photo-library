# Contribuindo com o Photo Library

O Photo Library é um projeto local-first para organizar fotografias com tags portáveis, buscar e revisar imagens semelhantes sem comprometer os arquivos originais.

Contribuições de código, documentação, testes, acessibilidade e compatibilidade com sistemas operacionais e formatos de imagem são bem-vindas.

## 1. Antes de começar

- Leia o [README](README.md), o [AGENTS.md](AGENTS.md) e o [roadmap](docs/ROADMAP.md).
- Consulte as [issues abertas](https://github.com/joaoeymard/photo-library/issues) para evitar trabalho duplicado.
- Para mudanças grandes, novas dependências, alterações de arquitetura ou operações sobre arquivos, abra uma issue para alinhar a proposta antes de implementar.
- Relatos de bugs devem incluir versão do projeto/Python, sistema operacional, passos para reproduzir, resultado esperado e resultado observado. Use exemplos sintéticos, sem caminhos, imagens ou informações privadas.

## 2. Ambiente de desenvolvimento

Faça um fork do repositório e clone a sua cópia:

```bash
git clone https://github.com/SEU-USUARIO/photo-library.git
cd photo-library
git switch -c feat/minha-contribuicao
python -m venv .venv
```

Ative o ambiente virtual conforme o seu sistema:

- Linux/macOS: `source .venv/bin/activate`
- Windows (PowerShell): `.\.venv\Scripts\Activate.ps1`

Se a ativação no Windows estiver bloqueada, use diretamente `.\.venv\Scripts\python.exe` no lugar de `python`, sem mudar as configurações de segurança.

```bash
python -m pip install -e ".[test,heic]"
python -m unittest discover -s tests -v
python -m photo_library.cli serve
```

Acesse o painel local em http://127.0.0.1:8765. Instale o ExifTool a partir da [fonte oficial](https://exiftool.org/) para executar os testes de escrita incorporada. As dependências de IA são opcionais; use pesos locais confiáveis e não inclua checkpoints no Git.

## 3. Diretrizes de engenharia

- Mantenha o processamento e o armazenamento locais por padrão.
- Preserve a arquitetura existente: a CLI e o painel compartilham as regras em `photo_library/`. Não duplique regras de negócio na interface.
- Prefira alterações pequenas e focadas, nomes claros, type hints quando úteis e mensagens de erro acionáveis.
- Preserve a compatibilidade com Python 3.10+ e, sempre que possível, Windows, Linux e macOS.
- Evite dependências novas sem necessidade; explique o impacto e a licença de terceiros ao propor uma.
- Mudanças no banco devem considerar migração e preservação dos índices existentes.
- Atualize README, AGENTS.md ou a skill do Codex sempre que comandos ou comportamentos mudarem.
- Caso use um agente de IA para desenvolver, revise o código e os testes antes de abrir o PR.

### Integridade e privacidade

Estas regras são essenciais:

- Não envie arquivos pessoais, miniaturas, metadados, embeddings, caminhos privados, credenciais ou bancos de dados para o Git ou serviços externos.
- Use somente imagens sintéticas geradas em diretórios temporários para testes automatizados.
- Não mova, sobrescreva, reencode ou apague originais de forma implícita.
- Grave tags em metadados padronizados quando o formato permitir; preserve metadados não relacionados e use sidecar quando necessário.
- Mutações devem ser verificáveis, auditáveis e recuperáveis. Operações destrutivas exigem confirmação explícita; a quarentena nunca deve ser substituída por exclusão automática.
- Similaridade visual é uma heurística, não prova de duplicidade. Não exclua fotografias com base exclusivamente no score.
- Não exponha a API local na rede sem um projeto de segurança explicitamente acordado.

## 4. Testes e validação

Execute a suíte antes de enviar uma contribuição:

```bash
python -m unittest discover -s tests -v
```

Adicione testes de regressão para cada correção ou nova regra de negócio. Mudanças que alteram arquivos devem testar preservação dos originais, falhas, tentativas de sobrescrita e recuperação. Informe no PR os testes opcionais que ficaram pendentes e por quê (por exemplo, falta de ExifTool ou de pesos de IA).

Para mudanças no painel, revise os fluxos afetados no navegador, incluindo estados vazios, erros, telas pequenas e navegação por teclado. Caso forneça screenshots, use exclusivamente dados sintéticos.

## 5. Envio do pull request

Use commits descritivos, preferencialmente no padrão Conventional Commits:

```bash
git add <arquivos-alterados>
git commit -m "feat: adicionar filtro por data"
git push -u origin feat/minha-contribuicao
```

Abra um pull request para a branch `main` do [repositório original](https://github.com/joaoeymard/photo-library). Descreva:

- Problema e solução, com referência à issue quando existir.
- Testes executados e resultados; limitações ou riscos conhecidos.
- Impacto nas fotos, metadados, banco e desempenho, quando aplicável.
- Instruções de reprodução ou validação e capturas sintéticas se a interface mudou.

Antes de enviar, verifique:

- [ ] Alterações relacionadas ao objetivo do PR.
- [ ] Testes executados e regressões cobertas.
- [ ] Documentação atualizada quando necessário.
- [ ] Nenhum dado pessoal, segredo, imagem real ou artefato de execução versionado.
- [ ] Nenhuma operação destrutiva sem confirmação e recuperação.

## 6. Licença

Ao enviar uma contribuição, você concorda que ela será disponibilizada sob a [licença MIT](LICENSE) do projeto. Envie somente código e materiais que você tenha o direito de compartilhar; preserve avisos de copyright e licenças de terceiros quando aplicável.
