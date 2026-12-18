// Tela de carregamento local. O Rust chama window.pegasusErro(...) quando o backend não sobe.
window.pegasusErro = function (titulo, detalhe) {
  var s = document.getElementById('status');
  var h = document.getElementById('hint');
  s.textContent = titulo;
  s.className = 'error';
  h.textContent = detalhe || '';
  h.hidden = !detalhe;
};
