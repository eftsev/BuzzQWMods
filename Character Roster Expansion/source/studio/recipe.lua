-- eftsev BZMODRC1 COPY and literal streams. Source and target offsets are zero-based.
local hash = "881d80e2f9fbf4c0d3c4f7ee726f5abed7f384eaae9935bf66e21c9adfc625cb"
local function leaf(path)
    local file = path:match("[^/]+$")
    return file:match("%.dec$") and "BCES00647_"..file:sub(1,-5) or file
end

return function(inputs)
    local blob = Studio.file(assert(inputs.recipe, "Select eftsev's recipe.bmm"), hash)
    local len = string.unpack("<I4",blob,9)
    local h = Studio.json(blob:sub(13,12+len))
    local count, ops = string.unpack("<I4",blob,13+len)
    local literals = ops + count*16
    local cache = {}
    local function source(index)
        if cache[index] ~= nil then return cache[index] end
        local s = h.sources[index+1]
        local candidates = {s.source}
        if s.source=="qtv_eu" then candidates[2]="qtv_us" end
        if s.source=="qtv_us" then candidates[2]="qtv_eu" end
        local result = false
        for _,id in ipairs(candidates) do
            if inputs[id] or id=="game" then
                local data = Studio.read(id,leaf(s.archive),s.entry)
                if data then
                    if Studio.sha1(data)==s.sha1 then result=data; break end
                    -- Another region may share only the requested slices.
                    -- Accept these only if the final target verifies.
                    if id~="game" and not result then result=data end
                end
            end
        end
        cache[index]=result
        return result
    end
    local function rebuild(entry, fallback, partial)
        local pos,n = table.unpack(entry.lit)
        local lit = n>0 and Studio.inflate(blob:sub(literals+pos,literals+pos+n-1)) or ""
        local chunks, offset, cursor = {},0,1
        for k=entry.ops[1],entry.ops[1]+entry.ops[2]-1 do
            local kind,id,start,size=string.unpack("<I4I4I4I4",blob,ops+k*16)
            local chunk
            if kind==1 then
                local data=source(id)
                if data then chunk=data:sub(start+1,start+size) end
                if fallback and h.sources[id+1].source~="game" then
                    chunk=fallback:sub(offset+1,offset+size)
                end
            else
                chunk=lit:sub(cursor,cursor+size-1)
                cursor=cursor+size
            end
            if not chunk or #chunk~=size then return nil end
            chunks[#chunks+1]=chunk
            offset=offset+size
        end
        local result=table.concat(chunks)
        if partial or Studio.sha1(result)==entry.sha1 then return result end
    end
    local function voiceSource(entry)
        local _,id=string.unpack("<I4I4",blob,ops+entry.ops[1]*16)
        return h.sources[id+1].entry
    end
    local function archive(e) return leaf(h.archives[e.archive+1].path) end
    return {entries=h.entries, archive=archive, rebuild=rebuild, voiceSource=voiceSource,
            clear=function() cache={} end}
end
