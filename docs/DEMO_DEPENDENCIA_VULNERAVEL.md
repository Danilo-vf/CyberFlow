# Branch de demonstração — dependência vulnerável

## Alteração a demonstrar

Na `main` consultada em 07/12/2026, `requirements.txt` fixa `flask-cors==6.0.0`. Para a demonstração, criar uma branch separada e alterar somente essa dependência para `flask-cors==4.0.1`.

`flask-cors==4.0.1` é afetado pelo CVE-2024-6221 (GHSA-hxwh-jpp2-84pm / PYSEC-2024-71). As versões anteriores à 4.0.2 são afetadas; a correção começa em 4.0.2. O NVD classifica o CVE como HIGH, CVSS 3.1 7.5. O workflow `devsecops.yml` executa `pip-audit -r requirements.txt` e Trivy com severidades HIGH/CRITICAL e `exit-code: '1'`.

Fontes:
- https://github.com/advisories/GHSA-hxwh-jpp2-84pm
- https://nvd.nist.gov/vuln/detail/CVE-2024-6221
- https://github.com/pypa/advisory-database/blob/main/vulns/flask-cors/PYSEC-2024-71.yaml

## Comandos no Git Bash

Antes de começar, salve ou conclua o PR de QA. A branch de demonstração deve nascer da `main` atualizada.

```bash
git status
git switch main
git pull --ff-only origin main
git switch -c demo/dependencia-vulneravel
```

Altere a versão no `requirements.txt`:

```bash
python -c "from pathlib import Path; p=Path('requirements.txt'); t=p.read_text(encoding='utf-8'); old='flask-cors==6.0.0'; assert old in t, 'A versão esperada não foi encontrada; confira requirements.txt'; p.write_text(t.replace(old, 'flask-cors==4.0.1'), encoding='utf-8')"
```

Confira que somente essa linha foi alterada:

```bash
git diff -- requirements.txt
```

Execute a auditoria local. A reprovação e a identificação do CVE são o resultado esperado nesta branch:

```bash
python -m pip install pip-audit
pip-audit -r requirements.txt
```

Envie a branch:

```bash
git add requirements.txt
git commit -m "demo: reintroduz dependencia vulneravel"
git push -u origin demo/dependencia-vulneravel
```

Abra um Pull Request de `demo/dependencia-vulneravel` para `main`. Confirme a reprovação do job de dependências (`pip-audit`) e/ou Trivy.

**Não faça merge desse Pull Request.** A branch deve permanecer aberta apenas para demonstrar o bloqueio.

## Condição para o bloqueio real do merge

Um check vermelho, isoladamente, não impede o merge. Nas configurações de proteção da `main`, os checks da CI e DevSecOps precisam estar configurados como obrigatórios. Confirme isso antes da demonstração do bloqueio.

## Conferência

- [ ] A `main` permanece com `flask-cors==6.0.0`.
- [ ] A branch de demonstração altera somente para `flask-cors==4.0.1`.
- [ ] `pip-audit` identifica o CVE-2024-6221.
- [ ] O workflow DevSecOps reprova no job de dependências e/ou Trivy.
- [ ] A proteção da `main` exige os checks relevantes.
- [ ] O Pull Request continua aberto e sem merge.
