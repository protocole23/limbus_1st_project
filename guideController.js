const guides = require('../models/guideModel');
async function floorPacks(req, res, next) {
  try {
    res.json((await guides.listFloorPacks()).rows);
  } catch (error) { next(error); }
}

async function priorities(req, res, next) {
  try {
    res.json((await guides.listPriorities({ keyword: req.query.keyword })).rows);
  } catch (error) { next(error); }
}

module.exports = { floorPacks, priorities };
