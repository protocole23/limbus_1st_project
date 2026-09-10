require('dotenv').config();
const path = require('path');
const express = require('express');
const api = require('./routes/api');

const app = express();
app.use(express.json({ limit: '100kb' }));
app.use(express.static(path.join(__dirname, '..', 'public')));
app.use('/api', api);
app.use((req, res) => res.status(404).json({ error: '요청한 리소스를 찾을 수 없습니다.' }));
app.use((error, req, res, next) => {
  console.error(error);
  if (error.code === '23505') return res.status(409).json({ error: '이미 존재하는 데이터입니다.' });
  res.status(500).json({ error: '서버 오류가 발생했습니다.' });
});

const port = Number(process.env.PORT || 3000);
app.listen(port, () => console.log(`Limbus Mirror Guide: http://localhost:${port}`));
