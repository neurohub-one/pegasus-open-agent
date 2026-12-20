import { describe, expect, it } from 'vitest';
import { explicarErro } from './erros';

describe('explicarErro', () => {
  it('chave faltando aponta a configuração certa', () => {
    const e = explicarErro('gemini_key_missing', 400, 'x');
    expect(e.titulo).toBe('Falta a chave do Gemini.');
    expect(e.como[0]).toContain('GEMINI_API_KEY');
    expect(e.abrir).toBe('configuracoes');
    expect(explicarErro('ai_key_missing', 400, 'x').titulo).toMatch(/Nenhum modelo/);
  });
  it('limites, instabilidade e rede', () => {
    expect(explicarErro('groq_http_429', 502, 'x').titulo).toMatch(/Groq atingiu o limite/);
    expect(explicarErro('claude_http_529', 502, 'x').titulo).toMatch(/Claude está instável/);
    expect(explicarErro('gemini_network', 502, 'x').titulo).toMatch(/Sem conexão com o Gemini/);
    expect(explicarErro('claude_unauthorized', 401, 'x').titulo).toMatch(/recusada/);
    expect(explicarErro('offline', 0, 'x').titulo).toMatch(/servidor do Pegasus/);
  });
  it('desconhecido mostra a mensagem e manda para o status', () => {
    const e = explicarErro('coisa_nova', 400, 'Algo estranho.');
    expect(e.como[0]).toBe('Algo estranho.');
    expect(e.abrir).toBe('status');
  });
});
