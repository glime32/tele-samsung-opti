'use strict';
// Un saut dans le film abandonne la réponse en cours : elle doit rendre sa connexion, sinon tout bloque après 8.
// Le relais du paquet tourne ici, avec un faux site de films sur 127.0.0.1.
//   node tools/essai-abandons-films.js DOSSIER/service/server/proxy.js
const assert = require('assert');
const http = require('http');
const path = require('path');
const { handleProxy } = require(path.resolve(process.argv[2]));

const GROS = 8 * 1024 * 1024;
const film = Buffer.alloc(GROS, 7);
let connexions = 0;
const site = http.createServer({ keepAliveTimeout: 60000 }, (demande, reponse) => {
  const debut = Number((/bytes=(\d+)-/.exec(demande.headers.range || '') || [0, 0])[1]);
  const bout = demande.url === '/petit' ? film.subarray(debut, debut + 1000) : film.subarray(debut);
  const repondre = () => {
    reponse.writeHead(206, { 'content-length': bout.length, 'content-range': `bytes ${debut}-${debut + bout.length - 1}/${GROS}` });
    reponse.end(bout);
  };
  if (demande.url === '/lent') setTimeout(repondre, 500);
  else repondre();
});
site.on('connection', () => connexions++);
const ecouter = (serveur) => new Promise((ok) => serveur.listen(0, '127.0.0.1', () => ok(serveur.address().port)));

(async () => {
  const base = `http://127.0.0.1:${await ecouter(site)}`;
  const port = await ecouter(http.createServer((q, r) => handleProxy({ u: base + q.url }, q, r)));

  const demander = (chemin, debut, quand) => new Promise((ok) => {
    const finir = (r) => { clearTimeout(limite); d.destroy(); ok(r); };
    const limite = setTimeout(() => finir('BLOQUÉ'), 8000);
    const d = http.get({ host: '127.0.0.1', port, path: chemin, agent: false, headers: { range: `bytes=${debut}-` } }, (r) => {
      if (quand === 'pendant') return r.once('data', () => finir('abandon'));
      let recu = 0;
      r.on('data', (c) => { recu += c.length; }).on('end', () => finir(recu));
    });
    d.on('error', () => finir('erreur'));
    if (quand === 'avant') setTimeout(() => finir('abandon'), 50);
  });

  for (let i = 0; i < 20; i++) assert.strictEqual(await demander('/petit', 1000 * i), 1000);
  console.log(`20 demandes normales : ${connexions} connexion(s) vers le site`);
  const reutilise = connexions === 1;
  assert.strictEqual(await demander('/gros', 0), GROS);

  let bloque = false;
  for (const [quand, chemin] of [['pendant', '/gros'], ['avant', '/lent']]) {
    await Promise.all(Array.from({ length: 20 }, (_, i) => demander(chemin, (i % 2) * 1000000, quand)));
    const r = await demander('/petit', 0);
    console.log(`20 sauts ${quand} la réponse : la demande suivante ${r === 1000 ? 'répond' : r}`);
    bloque = bloque || r !== 1000;
  }
  process.exit(reutilise && !bloque ? 0 : 1);
})().catch((e) => { console.error(e); process.exit(1); });
