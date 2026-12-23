// Only exact, unique supplier numbers. No circuit or project data is sent to search.
const records = {}, choices = {};
for (const key of __CLI__.args.ids) {
    const [id, uuidFilter] = key.split("@");
    const matches = (await eda.lib_Device.search(id, undefined, undefined, 2, 10, 1))
        .filter(item => item.supplierId === id && (!uuidFilter || item.uuid === uuidFilter));
    if (!matches.length) throw Error(id + " 未找到匹配的器件");
    if (matches.length > 1) {
        choices[id] = matches.map(m => ({name: m.name, symbol: m.symbolName,
            footprint: m.footprintName, key: id + "@" + m.uuid}));
        continue;
    }
    const hit = matches[0];
    const d = await eda.lib_Device.get(hit.uuid, hit.libraryUuid);
    const {symbol, footprint} = d.association;
    if (!symbol || !footprint || d.uuid !== hit.uuid || d.libraryUuid !== hit.libraryUuid ||
        d.subPartNames.length !== 1 || d.subPartNames[0] !== hit.symbolName + ".1" ||
        d.property.otherProperty["Supplier Part"] !== id)
        throw Error(id + " 需可核对的单单元符号和封装");
    const {uuid, pins, bodyBBox} = await eda.lib_Symbol.getGeometry(symbol.uuid, symbol.libraryUuid);
    if (uuid !== symbol.uuid || !pins.length || !bodyBBox) throw Error(id + " 缺真实符号几何");
    const fields = ["Value", "Name", "Designator", "Supplier Part", "Manufacturer Part", "Tolerance"];
    records[id] = {
        device: {uuid: d.uuid, libraryUuid: d.libraryUuid, name: d.name,
            symbol: {...symbol, name: hit.symbolName}, footprint: {...footprint, name: hit.footprintName},
            otherProperty: Object.fromEntries(fields.map(k => [k, d.property.otherProperty[k]]))},
        geometry: {uuid, pins, bodyBBox}
    };
}
return Object.keys(choices).length ? {choices} : records;
