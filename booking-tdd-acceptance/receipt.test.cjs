const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {test} = require("node:test");
const vm = require("node:vm");
const receipt = require("./requirements.json")["W-KEY"];

const html = readFileSync(process.argv[2], "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

for (const example of receipt.samples) {
  test("receipt payload matches the booking: " + example.case, () => {
    let activate;
    const actions = [];
    const button = {addEventListener(event, fn) {
      assert.equal(event, "click");
      activate = fn;
    }};
    const view = {querySelector: () => button};
    const query = new URLSearchParams({profile: "target"});
    if (example.booking !== null) query.set("booking", example.booking);
    const document = {
      getElementById: () => view,
      createElement(tag) {
        assert.equal(tag, "a");
        return {click() { actions.push({filename: this.download, href: this.href}); }};
      }
    };
    vm.runInNewContext(script, {document, location: {search: "?" + query}, URLSearchParams, encodeURIComponent});
    for (let step = 0; step < 4; step++) activate();
    assert.equal(actions.length, 1);
    assert.equal(actions[0].filename, receipt.filename);
    assert.equal(decodeURIComponent(actions[0].href.split(",")[1]), example.text, "wrong booking in receipt bytes");
  });
}
