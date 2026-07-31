# unslothai/unsloth

- **Repositório**: unslothai/unsloth
- **URL**: https://github.com/unslothai/unsloth
- **Capacidade**: audio
- **Decisão**: observar
- **Licença**: Apache-2.0
- **Última coleta**: 2026-07-29T00:01:41Z

## O que faz, como integra e o que custa operar

Suporte para carregamento de dados multimodais e otimização de treinamento via torchcodec e CUDA.

## Bloqueios e alertas

Necessita de isolamento estrito das pastas sob AGPL-3.0 no pipeline de CI/CD para assegurar conformidade com a licença Apache-2.0 do core.

## Veredito

Excelente interface para ajuste fino de LLMs/modelos multimodais, mas exige atenção redobrada: embora o núcleo do repositório seja Apache-2.0, as pastas opcionais 'studio/*' e 'unsloth_cli/*' são sob licença AGPLv3, trazendo risco de contágio de licença se importadas incorretamente.
