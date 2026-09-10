const catalog = require('../models/catalogModel');

function createListHandler(kind) {
  return async (req, res, next) => {
    try { res.json((await catalog.list(kind, req.query)).rows); } catch (error) { next(error); }
  };
}

module.exports = { createListHandler };
