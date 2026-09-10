const { nanoid } = require('nanoid');
const builds = require('../models/buildModel');

function validate(body) {
  if (!body.title || typeof body.title !== 'string' || body.title.trim().length > 120) return '제목은 1~120자로 입력하세요.';
  if (!Array.isArray(body.slots) || body.slots.length > 12) return '슬롯은 0~12개여야 합니다.';
  if (body.formationCode && typeof body.formationCode !== 'string') return '포메이션 코드는 텍스트만 저장할 수 있습니다.';
  return null;
}

async function get(req, res, next) {
  try {
    const build = await builds.getByShareId(req.params.shareId);
    if (!build) return res.status(404).json({ error: '빌드를 찾을 수 없습니다.' });
    res.json(build);
  } catch (error) { next(error); }
}

async function create(req, res, next) {
  try {
    const message = validate(req.body);
    if (message) return res.status(400).json({ error: message });
    const build = await builds.create({ ...req.body, title: req.body.title.trim(), shareId: nanoid(8) });
    res.status(201).json(build);
  } catch (error) { next(error); }
}

async function update(req, res, next) {
  try {
    const message = validate(req.body);
    if (message) return res.status(400).json({ error: message });
    const build = await builds.update(req.params.shareId, req.body);
    if (!build) return res.status(404).json({ error: '빌드를 찾을 수 없습니다.' });
    res.json(build);
  } catch (error) { next(error); }
}

module.exports = { get, create, update };
