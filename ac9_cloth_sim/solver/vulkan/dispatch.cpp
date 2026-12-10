// SPDX-License-Identifier: GPL-3.0-or-later
// Headless Vulkan 1.1 compute. The worker owns one context per stage.
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
#include <vulkan/vulkan.h>

namespace {
constexpr uint32_t buffers = 7;
struct Dispatch {
    uint32_t op, first, count;
};
struct Buffer {
    VkBuffer buffer{};
    VkDeviceMemory memory{};
    void *mapped{};
};

void check(VkResult r, const char *action) {
    if (r != VK_SUCCESS)
        throw std::runtime_error(std::string(action) + " (VkResult " + std::to_string(r) + ")");
}
struct Stage {
    VkInstance instance{};
    VkPhysicalDevice gpu{};
    VkDevice device{};
    VkQueue queue{};
    VkDescriptorPool descriptors{};
    VkDescriptorSetLayout layout{};
    VkDescriptorSet set{};
    VkPipelineLayout pipeline_layout{};
    VkPipeline pipeline{};
    VkShaderModule shader{};
    VkCommandPool pool{};
    VkCommandBuffer command{};
    VkFence fence{};
    VkPhysicalDeviceProperties props{};
    std::array<Buffer, buffers> storage{};

    ~Stage() {
        if (device) {
            vkDeviceWaitIdle(device);
            vkDestroyFence(device, fence, nullptr);
            vkDestroyCommandPool(device, pool, nullptr);
            vkDestroyPipeline(device, pipeline, nullptr);
            vkDestroyShaderModule(device, shader, nullptr);
            vkDestroyPipelineLayout(device, pipeline_layout, nullptr);
            vkDestroyDescriptorPool(device, descriptors, nullptr);
            vkDestroyDescriptorSetLayout(device, layout, nullptr);
            for (auto &b : storage) {
                if (b.mapped)
                    vkUnmapMemory(device, b.memory);
                vkDestroyBuffer(device, b.buffer, nullptr);
                vkFreeMemory(device, b.memory, nullptr);
            }
            vkDestroyDevice(device, nullptr);
        }
        if (instance)
            vkDestroyInstance(instance, nullptr);
    }

    void open(const char *file, const uint64_t *sizes, void **maps) {
        VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
        app.pApplicationName = "AC9 Cloth Sim";
        app.apiVersion = VK_API_VERSION_1_1;
        VkInstanceCreateInfo instance_info{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
        instance_info.pApplicationInfo = &app;
        check(vkCreateInstance(&instance_info, nullptr, &instance), "Create Vulkan instance");
        uint32_t n = 0, family = 0;
        int best = -1;
        check(vkEnumeratePhysicalDevices(instance, &n, nullptr), "Enumerate Vulkan devices");
        std::vector<VkPhysicalDevice> devices(n);
        if (n)
            check(vkEnumeratePhysicalDevices(instance, &n, devices.data()), "Read Vulkan devices");
        for (auto candidate : devices) {
            VkPhysicalDeviceProperties p;
            vkGetPhysicalDeviceProperties(candidate, &p);
            if (p.apiVersion < VK_API_VERSION_1_1 ||
                p.limits.maxPerStageDescriptorStorageBuffers < buffers ||
                p.limits.maxDescriptorSetStorageBuffers < buffers)
                continue;
            uint32_t count;
            vkGetPhysicalDeviceQueueFamilyProperties(candidate, &count, nullptr);
            std::vector<VkQueueFamilyProperties> families(count);
            vkGetPhysicalDeviceQueueFamilyProperties(candidate, &count, families.data());
            // Keep software implementations available for explicit Vulkan deployments and CI.
            int score = p.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU     ? 3
                        : p.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU ? 2
                        : p.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU            ? 0
                                                                                 : 1;
            for (uint32_t f = 0; f < count; ++f) {
                if ((families[f].queueFlags & VK_QUEUE_COMPUTE_BIT) && score > best) {
                    gpu = candidate;
                    family = f;
                    props = p;
                    best = score;
                }
            }
        }
        if (!gpu)
            throw std::runtime_error("No compatible Vulkan 1.1 compute device was found");
        float priority = 1;
        VkDeviceQueueCreateInfo q{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        q.queueFamilyIndex = family;
        q.queueCount = 1;
        q.pQueuePriorities = &priority;
        VkDeviceCreateInfo dev{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
        dev.queueCreateInfoCount = 1;
        dev.pQueueCreateInfos = &q;
        check(vkCreateDevice(gpu, &dev, nullptr, &device), "Create Vulkan device");
        vkGetDeviceQueue(device, family, 0, &queue);
        VkPhysicalDeviceMemoryProperties memory;
        vkGetPhysicalDeviceMemoryProperties(gpu, &memory);
        std::array<VkDescriptorSetLayoutBinding, buffers> bindings{};
        std::array<VkDescriptorBufferInfo, buffers> info{};
        for (uint32_t i = 0; i < buffers; ++i) {
            if (!sizes[i] || sizes[i] > props.limits.maxStorageBufferRange)
                throw std::runtime_error("Garment exceeds the device storage-buffer limit");
            auto &b = storage[i];
            VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
            bc.size = sizes[i];
            bc.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
            bc.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
            check(vkCreateBuffer(device, &bc, nullptr, &b.buffer), "Create cloth buffer");
            VkMemoryRequirements req;
            vkGetBufferMemoryRequirements(device, b.buffer, &req);
            int type = -1;
            for (uint32_t t = 0; t < memory.memoryTypeCount; ++t) {
                auto flags = memory.memoryTypes[t].propertyFlags;
                auto host =
                    VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
                if (!(req.memoryTypeBits & (1u << t)) ||
                    (flags & host) != static_cast<uint32_t>(host))
                    continue;
                type = t;
                if (flags & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT)
                    break;
            }
            if (type < 0)
                throw std::runtime_error(
                    "No coherent host-visible Vulkan memory for cloth buffers");
            VkMemoryAllocateInfo alloc{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
            alloc.allocationSize = req.size;
            alloc.memoryTypeIndex = static_cast<uint32_t>(type);
            check(vkAllocateMemory(device, &alloc, nullptr, &b.memory), "Allocate cloth memory");
            check(vkBindBufferMemory(device, b.buffer, b.memory, 0), "Bind cloth buffer");
            check(vkMapMemory(device, b.memory, 0, sizes[i], 0, &b.mapped), "Map cloth buffer");
            maps[i] = b.mapped;
            bindings[i] = {i, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT,
                           nullptr};
            info[i] = {b.buffer, 0, sizes[i]};
        }
        VkDescriptorSetLayoutCreateInfo dl{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
        dl.bindingCount = buffers;
        dl.pBindings = bindings.data();
        check(vkCreateDescriptorSetLayout(device, &dl, nullptr, &layout),
              "Create descriptor layout");
        VkDescriptorPoolSize capacity{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, buffers};
        VkDescriptorPoolCreateInfo dp{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
        dp.maxSets = 1;
        dp.poolSizeCount = 1;
        dp.pPoolSizes = &capacity;
        check(vkCreateDescriptorPool(device, &dp, nullptr, &descriptors), "Create descriptor pool");
        VkDescriptorSetAllocateInfo sa{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
        sa.descriptorPool = descriptors;
        sa.descriptorSetCount = 1;
        sa.pSetLayouts = &layout;
        check(vkAllocateDescriptorSets(device, &sa, &set), "Allocate descriptor set");
        std::array<VkWriteDescriptorSet, buffers> writes{};
        for (uint32_t i = 0; i < buffers; ++i) {
            auto &w = writes[i];
            w.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            w.dstSet = set;
            w.dstBinding = i;
            w.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
            w.descriptorCount = 1;
            w.pBufferInfo = &info[i];
        }
        vkUpdateDescriptorSets(device, buffers, writes.data(), 0, nullptr);
        std::ifstream fp(file, std::ios::binary | std::ios::ate);
        if (!fp)
            throw std::runtime_error("Cannot open the AC9 SPIR-V shader");
        auto bytes = fp.tellg();
        if (bytes <= 0 || bytes % 4)
            throw std::runtime_error("Invalid AC9 SPIR-V module");
        std::vector<uint32_t> words(static_cast<size_t>(bytes) / 4);
        fp.seekg(0);
        fp.read(reinterpret_cast<char *>(words.data()), bytes);
        if (!fp)
            throw std::runtime_error("Incomplete AC9 SPIR-V module");
        VkShaderModuleCreateInfo sm{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        sm.codeSize = bytes;
        sm.pCode = words.data();
        check(vkCreateShaderModule(device, &sm, nullptr, &shader), "Create compute shader");
        VkPushConstantRange range{VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(Dispatch)};
        VkPipelineLayoutCreateInfo pl{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        pl.setLayoutCount = 1;
        pl.pSetLayouts = &layout;
        pl.pushConstantRangeCount = 1;
        pl.pPushConstantRanges = &range;
        check(vkCreatePipelineLayout(device, &pl, nullptr, &pipeline_layout),
              "Create pipeline layout");
        VkComputePipelineCreateInfo pc{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
        pc.layout = pipeline_layout;
        pc.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        pc.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
        pc.stage.module = shader;
        pc.stage.pName = "main";
        check(vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pc, nullptr, &pipeline),
              "Create cloth compute pipeline");
        VkCommandPoolCreateInfo cp{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
        cp.queueFamilyIndex = family;
        check(vkCreateCommandPool(device, &cp, nullptr, &pool), "Create command pool");
        VkCommandBufferAllocateInfo ca{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
        ca.commandPool = pool;
        ca.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
        ca.commandBufferCount = 1;
        check(vkAllocateCommandBuffers(device, &ca, &command), "Allocate command buffer");
        VkFenceCreateInfo fc{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        check(vkCreateFence(device, &fc, nullptr, &fence), "Create Vulkan fence");
    }
    void record(const Dispatch *steps, size_t count) {
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        check(vkBeginCommandBuffer(command, &begin), "Begin cloth commands");
        vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
        vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline_layout, 0, 1,
                                &set, 0, nullptr);
        VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        barrier.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
        barrier.dstAccessMask = VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_SHADER_READ_BIT;
        for (size_t i = 0; i < count; ++i) {
            auto step = steps[i];
            while (step.count) {
                const uint32_t limit =
                    props.limits.maxComputeWorkGroupCount[0] * uint64_t(64) > UINT32_MAX
                        ? UINT32_MAX - 63
                        : props.limits.maxComputeWorkGroupCount[0] * 64;
                Dispatch chunk{step.op, step.first, std::min(step.count, limit)};
                vkCmdPushConstants(command, pipeline_layout, VK_SHADER_STAGE_COMPUTE_BIT, 0,
                                   sizeof(chunk), &chunk);
                vkCmdDispatch(command, (chunk.count + 63) / 64, 1, 1);
                step.first += chunk.count;
                step.count -= chunk.count;
            }
            vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                                 VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &barrier, 0, nullptr,
                                 0, nullptr);
        }
        barrier.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                             VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &barrier, 0, nullptr, 0, nullptr);
        check(vkEndCommandBuffer(command), "End cloth commands");
    }
    void advance() {
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &command;
        check(vkResetFences(device, 1, &fence), "Reset Vulkan fence");
        check(vkQueueSubmit(queue, 1, &submit, fence), "Submit cloth frame");
        check(vkWaitForFences(device, 1, &fence, VK_TRUE, UINT64_MAX), "Wait for cloth frame");
    }
};
thread_local std::string last_error;
} // namespace
extern "C" {
const char *ac9_vk_error() { return last_error.c_str(); }
void *ac9_vk_open(const char *shader, const uint64_t *sizes, void **maps, char *name,
                  uint32_t *type) {
    try {
        auto s = std::make_unique<Stage>();
        s->open(shader, sizes, maps);
        std::snprintf(name, VK_MAX_PHYSICAL_DEVICE_NAME_SIZE, "%s", s->props.deviceName);
        *type = s->props.deviceType;
        return s.release();
    } catch (const std::exception &e) {
        last_error = e.what();
        return nullptr;
    }
}
int ac9_vk_record(Stage *stage, const Dispatch *d, size_t n) {
    try {
        stage->record(d, n);
        return 0;
    } catch (const std::exception &e) {
        last_error = e.what();
        return -1;
    }
}
int ac9_vk_step(Stage *stage) {
    try {
        stage->advance();
        return 0;
    } catch (const std::exception &e) {
        last_error = e.what();
        return -1;
    }
}
void ac9_vk_close(Stage *stage) { delete stage; }
}
