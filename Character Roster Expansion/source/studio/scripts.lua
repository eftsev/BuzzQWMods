local pack,unpack=string.pack,string.unpack
local function constant(s) return pack(">BI4",4,#s+1)..s.."\0" end
local function cameras()
    local t={string.rep("\0",1174),constant("ResourceManagement"),constant("AddEdgeModelMapping")}
    for name in ("80SGIRL CHEERY GENERAL MIME MONSTER QUIZMAN VAMPIRE VILLAIN OVERLORD GRAN KNIGHT NURSE WRESTLER BALLERINA RAZOR YOGI ROBOTSUIT STEVIE NERD PELVIS ACTIONGIRL GINA ASH NAPOLEON SAKURA CAVEGIRL"):gmatch("%S+") do
        t[#t+1]=constant("CAMERA_"..name.."_PIP")..constant("CA.PIP"..name.."PARENT")
    end
    return table.concat(t)
end

-- Some identical fields were deduplicated against another game's scripts.
-- Fill only those ranges from the local template. Check the final recipe hash.
local bones={
    Ash={"AshSpine3","AshHead"}, Napoleon={"Nap_Spine3","Nap_Head"},
    CaveGirl={"Cavegirl_SpineCATRigSpine1","Cavegirl_Head"},
    Gina={"GinaSpine2","GinaHead"},ActionGirl={"AGirl_Spine3","AGirl_Head"},
    Sakura={"SakuraRigSpine3","SakuraRigHead"}
}
local function template(base,name,id)
    local count,p=unpack(">I4",base,257)
    local result={base:sub(1,p-1)}
    for i=1,count do
        local tag=base:byte(p)
        if tag==3 then
            result[#result+1]=pack(">Bf",3,id)
            p=p+5
        else
            assert(tag==4)
            local n,start=unpack(">I4",base,p+1)
            local s=base:sub(start,start+n-2)
            p=start+n
            if bones[name] then
                s=s:gsub("Nerd_Spine3",bones[name][1]):gsub("Nerd_Head",bones[name][2])
            end
            s=s:gsub("NERD",name:upper()):gsub("Nerd",name):gsub("CharacterName_2","CharacterName_"..id)
            if name=="Gina" then s=s:gsub("_ALT0","_ALT_0") end
            if name=="ActionGirl" then s=s:gsub("_SEL_ActionGirl","_SEL_Trixie") end
            result[#result+1]=constant(s)
        end
    end
    return table.concat(result)..base:sub(p)
end

-- Rebuild the default LOADK list from the 12 stock slots and verified additions.
local ids={44,34,36,39,46,5,2,3,8,12,13,18,25,35}
local function order(data)
    local list={}
    if not data then return list end
    local words=unpack(">I4",data,29)
    if words<51 or words>65 then return list end
    for i=48,words-4 do
        local word=unpack(">I4",data,33+i*4)
        local id=ids[(word>>14)-15]
        if id then list[#list+1]=id end
    end
    return list
end
local function roster(data,enabled,previous)
    -- Use the original retail default order for stock slots on fresh builds.
    local code={data:sub(33,32+36*4),previous and previous:sub(177,224) or data:sub(113,160)}
    local count=12
    local function append(id)
        if not enabled[id] then return end
        for i,k in ipairs(ids) do
            if k==id then
                code[#code+1]=pack(">I4",1 | ((count+2)<<6) | ((15+i)<<14))
                count=count+1
                enabled[id]=nil
            end
        end
    end
    for _,id in ipairs(order(previous)) do append(id) end
    for _,id in ipairs(ids) do append(id) end
    code[#code+1]=pack(">I4",(count<<23)|0x4062)..data:sub(285,292)
    local bytes=table.concat(code)
    return data:sub(1,28)..pack(">I4",#bytes//4)..bytes..data:sub(293)
end
return {cameras=cameras,template=template,roster=roster,order=order}
