/** Fase 8: regras simples da senha do celular, as mesmas do servidor (celular.py). */
export const SENHA_MIN = 8;

export function problemaSenha(senha: string, repetida: string): string {
  if (senha.length < SENHA_MIN) return `A senha precisa ter pelo menos ${SENHA_MIN} caracteres.`;
  if (senha.length > 200) return 'Senha longa demais.';
  if (senha !== repetida) return 'As duas senhas não são iguais.';
  return '';
}

/** Tira https:// e a barra final, como o servidor faz ao salvar o endereço. */
export function limparEndereco(valor: string): string {
  return valor.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/+$/, '');
}
