local recipe=Studio.include("studio/recipe.lua")
local scripts=Studio.include("studio/scripts.lua")
local languages={"POL","CZE","CRO","GRC","RUS"}
local cast={
    {5,"Stevie"}, {2,"Nerd"}, {3,"Pelvis"}, {8,"ActionGirl"}, {12,"Gina"},
    {13,"Ash"}, {18,"Napoleon"}, {25,"Sakura"}, {35,"CaveGirl"}, {46,"RobotSuit"},
    {44,"Razor"}, {34,"Vampire"}, {36,"Ballerina"}, {39,"General"}
}
local function outputScript(name,bytes)
    Studio.write("GLOBALSCRIPTS.PAK",name,bytes)
    Studio.write("BCES00647_GLOBALSCRIPTS.SDAT",name,bytes)
end

local function voices(r,inputs,id,entries)
    if not entries then return {} end -- existing Quiz World voice
    local sources=id==46 and {"umq"} or {"qtv_eu","qtv_us"}
    local files={}
    for _,e in ipairs(entries) do
        local src=r.voiceSource(e)
        local bank=r.archive(e)
        local suffix=src:sub(4)
        local function clip(lang)
            for _,disc in ipairs(sources) do
                if inputs[disc] then
                    local sample=Studio.read(disc,bank,lang..suffix)
                    if sample and #sample>16 then return sample end
                end
            end
        end
        local fallback=clip(src:sub(1,3)) or clip("POL") or clip("USA") or clip("ENG") or clip("GBR")
        if not fallback then return nil end
        for _,lang in ipairs(languages) do
            files[lang..e.name:sub(4)]=clip(lang) or fallback
        end
    end
    return files
end

-- The second independent SEGS block shares a few ranges with Quiz TV EU.
-- For another edition use the corresponding stock block, preserving offsets
-- for all remaining blocks, including the additional portrait pages.
local function portraits(r,e)
    local data=r.rebuild(e)
    if data then return data end
    local partial=assert(r.rebuild(e,string.rep("\0",3100000),true))
    local base=assert(Studio.read("game","GLOBAL.PAK",e.name))
    local size,raw,off=string.unpack(">I2I2I4",base,25)
    local start=string.unpack(">I4",partial,29)-1
    local nextBlock=string.unpack(">I4",partial,37)-1
    assert(raw==0 and base:sub(1,4)=="segs" and start==16176 and nextBlock==30544)
    local chunk=base:sub(off,off+size-1)..string.rep("\0",(-size)%16)
    local delta=#chunk-(nextBlock-start)
    local header=partial:sub(1,12)..string.pack(">I4",#partial+delta)..partial:sub(17,24)
        ..string.pack(">I2",size)..partial:sub(27,32)
    local count=string.unpack(">I2",partial,7)
    for i=3,count do
        local p=17+8*(i-1)
        header=header..partial:sub(p,p+3)..string.pack(">I4",string.unpack(">I4",partial,p+4)+delta)
    end
    return header..partial:sub(#header+1,start)..chunk..partial:sub(nextBlock+1)
end

local function build(inputs)
    assert(inputs.qtv_eu or inputs.qtv_us or inputs.umq,"Select Quiz TV or Ultimate Music Quiz")
    if inputs.selection then inputs.selection=inputs.selection:gsub("%s+","") end
    local r=recipe(inputs)
    local graphics,definitions,banks,common={},{},{},{}
    for _,e in ipairs(r.entries) do
        local archive=r.archive(e)
        if e.archive==0 then
            local id=tonumber(e.name:match("/character_(%d+)%.clu"))
            if id then definitions[id]=e end
        elseif e.archive==32 then
            local model=e.name:match("BZ3_CONTESTANTS/BZ3_(%w+)/")
            if model then
                graphics[model]=graphics[model] or {}
                table.insert(graphics[model],e)
            end
        elseif e.archive>=2 and e.archive<=11 then
            local id=tonumber(archive:match("CHRSND(%d+)"))
            if e.name:sub(1,3)==(id==46 and "GRC" or "POL") then
                banks[id]=banks[id] or {}
                table.insert(banks[id],e)
            end
        elseif archive:match("^BCES00647_") and e.archive>1 then
            table.insert(common,e)
        end
    end
    local enabled,names={},{}
    local previous
    local atlas=r.entries[#r.entries]
    local list,camera,edge=r.entries[1],r.entries[19],r.entries[20]
    if inputs.mode~="Replace" then
        previous=Studio.read("previous","GLOBALSCRIPTS.PAK",list.name)
    end
    if previous then
        for _,id in ipairs(scripts.order(previous)) do
            for _,c in ipairs(cast) do
                if c[1]==id then
                    local name=c[2]
                    local def=definitions[id]
                    if def then outputScript(def.name,assert(Studio.read("previous","GLOBALSCRIPTS.PAK",def.name))) end
                    local bank=("CHRSND%02d.PAK"):format(id)
                    for _,key in ipairs(Studio.members("previous",bank)) do
                        Studio.write(bank,key,assert(Studio.read("previous",bank,key)))
                    end
                    for _,e in ipairs(graphics[name:upper()]) do
                        Studio.write("GLOBAL.PAK",e.name,assert(Studio.read("previous","GLOBAL.PAK",e.name)))
                    end
                    enabled[id]=true
                    names[#names+1]=name
                end
            end
        end
    end
    local existing=#names
    local base=assert(r.rebuild(definitions[2]),"Check your Quiz World update")
    local function add(id,name)
        if enabled[id] then return end
        if inputs.selection and inputs.selection~="" and not (","..inputs.selection..","):lower():find(","..name:lower()..",",1,true) then return end
        local def=definitions[id]
        local data=def and (r.rebuild(def) or r.rebuild(def,scripts.template(base,name,id)))
        if def and not data then return end
        local parts={}
        for _,e in ipairs(graphics[name:upper()] or {}) do
            local bytes=r.rebuild(e)
            if not bytes then return end
            parts[e.name]=bytes
        end
        if not next(parts) then return end
        local sounds=voices(r,inputs,id,banks[id])
        if not sounds then return end
        if def then outputScript(def.name,data) end
        for key,bytes in pairs(parts) do Studio.write("GLOBAL.PAK",key,bytes) end
        for key,bytes in pairs(sounds) do Studio.write(("CHRSND%02d.PAK"):format(id),key,bytes) end
        enabled[id]=true
        names[#names+1]=name
    end
    for _,c in ipairs(cast) do add(c[1],c[2]); r.clear() end
    assert(#names>existing,"No new complete characters. Select another disc or use Replace.")
    outputScript(list.name,scripts.roster(assert(r.rebuild(list)),enabled,previous))
    outputScript(camera.name,assert(r.rebuild(camera,scripts.cameras())))
    outputScript(edge.name,assert(r.rebuild(edge)))
    local old=previous and Studio.read("previous","GLOBAL.PAK",atlas.name)
    Studio.write("GLOBAL.PAK",atlas.name,r.rebuild(atlas) or old or portraits(r,atlas))
    for _,e in ipairs(common) do
        Studio.write(r.archive(e),e.name,assert(r.rebuild(e),"Mismatched Quiz World update: "..e.name))
    end
    return table.concat(names,", ")
end
return Studio.tools.register {
    sources={
        {id="recipe",kind="file",label="eftsev • recipe.bmm 1.0"},
        {id="qtv_eu",kind="disc",label="Quiz TV (BCES00303 / BCES00305)"},
        {id="qtv_us",kind="disc",label="Quiz TV (BCUS98145)"},
        {id="umq",kind="disc",label="Ultimate Music Quiz (BCES00831)"},
        {id="mode",kind="choice",label="Mode",options="Extend|Replace",default="Extend"},
        {id="selection",kind="text",label="Names (e.g. Stevie,Nerd) • empty = all"}
    },
    build=build
}
