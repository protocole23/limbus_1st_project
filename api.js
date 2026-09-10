const express = require('express');
const catalogController = require('../controllers/catalogController');
const buildController = require('../controllers/buildController');
const guideController = require('../controllers/guideController');

const router = express.Router();
router.get('/sinners', catalogController.createListHandler('sinners'));
router.get('/identities', catalogController.createListHandler('identities'));
router.get('/egos', catalogController.createListHandler('egos'));
router.get('/gifts', catalogController.createListHandler('gifts'));
router.post('/builds', buildController.create);
router.get('/builds/:shareId([A-Za-z0-9_-]{8})', buildController.get);
router.put('/builds/:shareId([A-Za-z0-9_-]{8})', buildController.update);
router.get('/floor-packs', guideController.floorPacks);
router.get('/gift-priorities', guideController.priorities);
module.exports = router;
