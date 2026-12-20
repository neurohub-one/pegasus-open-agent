import { describe, expect, it } from 'vitest';
import { linhaRegistro } from './maosRegistro';

describe('linhaRegistro', () => {
  it('traduz o evento e marca o que deu errado', () => {
    const ok = linhaRegistro({ ts: 0, evento: 'pasta_liberada', pasta: 'meu-projeto' });
    expect(ok).toMatchObject({ oque: 'Pasta liberada', onde: 'meu-projeto', ruim: false });
    const cmd = linhaRegistro({ ts: 0, evento: 'executado', resumo: 'npm test', resultado: { ok: true, codigo_saida: 1, duracao_ms: 2500 } });
    expect(cmd).toMatchObject({ oque: 'Executou (código 1, 2,5 s)', onde: 'npm test', ruim: true });
    const falhou = linhaRegistro({ ts: 0, evento: 'falhou', resumo: 'git push', resultado: { ok: false, mensagem: 'sem rede' } });
    expect(falhou).toMatchObject({ oque: 'Falhou', onde: 'git push · sem rede', ruim: true });
    expect(linhaRegistro({ ts: 0, evento: 'novo_evento' }).oque).toBe('novo_evento');
  });
});
